"""
Authentication Utilities
JWT token generation, password hashing, and authentication helpers
"""
import hashlib
import os
from datetime import datetime, timedelta
from typing import Optional

from fastapi import Depends, Header, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
import jwt
from passlib.context import CryptContext
from sqlalchemy.orm import Session

from database import get_db
from models import User

# Security configuration
SECRET_KEY = os.getenv("SECRET_KEY")
if not SECRET_KEY:
    raise RuntimeError(
        "SECRET_KEY environment variable is not set. Refusing to start with an "
        "insecure default — set SECRET_KEY in the environment (see .env.example)."
    )
ALGORITHM = "HS256"
# Default 24h if unset; .env.example documents this var so deployments can tune it.
try:
    ACCESS_TOKEN_EXPIRE_MINUTES = int(os.getenv("ACCESS_TOKEN_EXPIRE_MINUTES", "1440"))
except ValueError as e:
    raise RuntimeError(
        f"ACCESS_TOKEN_EXPIRE_MINUTES must be an integer, got "
        f"{os.getenv('ACCESS_TOKEN_EXPIRE_MINUTES')!r}"
    ) from e

pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")
security = HTTPBearer()


def hash_password(password: str) -> str:
    """Hash a password using bcrypt."""
    return pwd_context.hash(password)


def verify_password(plain_password: str, hashed_password: str) -> bool:
    """Verify a password against its hash."""
    return pwd_context.verify(plain_password, hashed_password)


def token_claims(user: User) -> dict:
    """"pwd" ties a token to the current password, so changing or resetting
    it ends every session signed in with the old one."""
    fingerprint = hashlib.sha256(user.hashed_password.encode()).hexdigest()[:16]
    return {"sub": str(user.id), "pwd": fingerprint}


def create_access_token(data: dict, expires_delta: Optional[timedelta] = None) -> str:
    """
    Create a JWT access token.

    Args:
        data: Dictionary to encode in the token
        expires_delta: Optional custom expiration time

    Returns:
        Encoded JWT token string
    """
    to_encode = data.copy()
    if expires_delta:
        expire = datetime.utcnow() + expires_delta
    else:
        expire = datetime.utcnow() + timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES)
    to_encode.update({"exp": expire})
    encoded_jwt = jwt.encode(to_encode, SECRET_KEY, algorithm=ALGORITHM)
    return encoded_jwt


def decode_token(token: str) -> dict:
    """
    Decode and verify a JWT token.

    Args:
        token: JWT token string

    Returns:
        Decoded token payload

    Raises:
        HTTPException: If token is invalid or expired
    """
    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
        return payload
    except jwt.PyJWTError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Could not validate credentials",
            headers={"WWW-Authenticate": "Bearer"},
        )


def get_authenticated_user(
    credentials: HTTPAuthorizationCredentials = Depends(security),
    db: Session = Depends(get_db),
) -> User:
    """
    Get the current authenticated user from JWT token.

    Args:
        credentials: HTTP Authorization credentials from request
        db: Database session

    Returns:
        Current authenticated User object

    Raises:
        HTTPException: If token is invalid or user not found
    """
    token = credentials.credentials
    payload = decode_token(token)
    user_id_str: str = payload.get("sub")
    if user_id_str is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Could not validate credentials",
        )

    # Convert user_id from string to int (JWT spec requires sub to be string)
    try:
        user_id = int(user_id_str)
    except (ValueError, TypeError):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid user ID in token",
        )

    user = db.get(User, user_id)
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User not found",
        )

    if payload.get("pwd") != token_claims(user)["pwd"]:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Please sign in again",
        )

    # A deactivated account must lose access immediately, not just at their
    # next login — otherwise an already-issued token keeps working until it
    # expires (up to ACCESS_TOKEN_EXPIRE_MINUTES later), defeating the point
    # of deactivating them from User Management.
    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Account is inactive",
        )

    return user


def require_platform_admin(user: User = Depends(get_authenticated_user)) -> User:
    """Authorize application owners, separately from school permissions."""
    if not user.is_platform_admin:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Application administrator access required",
        )
    return user


def get_current_user(
    credentials: HTTPAuthorizationCredentials = Depends(security),
    db: Session = Depends(get_db),
    x_school_id: int | None = Header(default=None, alias="X-School-ID"),
) -> User:
    """Authenticate and bind the request DB session to one school."""
    user = get_authenticated_user(credentials, db)
    from models import School, SchoolMembership
    # Membership selection is the one cross-tenant lookup required to bind
    # this request. The session defaults to school 1 before auth completes.
    db.info["school_id"] = None
    memberships = db.query(SchoolMembership).join(School).filter(
        SchoolMembership.user_id == user.id,
        SchoolMembership.is_active.is_(True),
        School.is_active.is_(True),
    ).all()
    membership = next((m for m in memberships if m.school_id == x_school_id), None) if x_school_id is not None else None
    if x_school_id is not None and membership is None:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="You do not have access to this school")
    if x_school_id is None and len(memberships) == 1:
        membership = memberships[0]
    if membership is None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Select a school context before accessing school data",
        )
    db.info["school_id"] = membership.school_id
    user.active_role = membership.role
    user.active_school_id = membership.school_id

    return user


def require_permission(*permission_keys: str):
    """Dependency factory layering on top of get_current_user — 403 for any
    authenticated user whose role grants none of permission_keys. Use as
    dependencies=[Depends(require_permission("..."))] on a router, or as a
    per-endpoint parameter when the endpoint also needs the resolved user."""
    def _check(current_user: User = Depends(get_current_user)) -> User:
        active_role = getattr(current_user, "active_role", current_user.role)
        granted = {p.key for p in active_role.permissions} if active_role else set()
        if granted.isdisjoint(permission_keys):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Missing required permission: {' or '.join(permission_keys)}",
            )
        return current_user
    return _check


def authenticate_user(db: Session, email: str, password: str) -> Optional[User]:
    """
    Authenticate a user by email and password.

    Args:
        db: Database session
        email: User email
        password: Plain text password

    Returns:
        User object if authentication successful, None otherwise
    """
    user = db.query(User).filter(User.email == email).first()
    if not user:
        return None
    if not verify_password(password, user.hashed_password):
        return None
    return user
