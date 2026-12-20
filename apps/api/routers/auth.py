"""
Authentication API
User registration, login, and profile management
"""
import hashlib
import logging
import os
import time
import secrets
from datetime import datetime, timedelta

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Request, status
from sqlalchemy import update
from sqlalchemy.orm import Session

from database import get_db
from models import PasswordResetToken, Permission, Role, User
from schemas import (
    UserRegister, UserLogin, Token, UserOut,
    ForgotPasswordRequest, ResetPasswordRequest, ChangePasswordRequest,
)
from utils.auth import (
    hash_password,
    verify_password,
    authenticate_user,
    create_access_token,
    token_claims,
    get_current_user,
)
from utils.audit import AuditLogger
from utils.email import (
    send_admin_new_account_email, send_password_changed_email, send_password_reset_email, send_welcome_email,
)
from utils.rate_limit import limiter

router = APIRouter(prefix="/auth", tags=["Authentication"])
logger = logging.getLogger(__name__)

RESET_TOKEN_EXPIRE_MINUTES = 30


def _hash_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


@router.post("/register", response_model=UserOut, status_code=201)
@limiter.limit("5/minute")
def register(request: Request, data: UserRegister, background_tasks: BackgroundTasks, db: Session = Depends(get_db)):
    """
    Register a new user account.

    Args:
        request: Required by the rate limiter (5/minute) to key on client IP
        data: User registration data (email, password, optional full_name)
        db: Database session

    Returns:
        Created user information

    Raises:
        HTTPException: 400 if email already registered
        HTTPException: 422 if the password is too short
    """
    if len(data.password) < 6:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Password must be at least 6 characters",
        )

    # Check if user already exists
    existing_user = db.query(User).filter(User.email == data.email).first()
    if existing_user:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Email already registered",
        )

    # Create new user
    hashed_pw = hash_password(data.password)
    new_user = User(
        email=data.email,
        hashed_password=hashed_pw,
        full_name=data.full_name,
        is_active=False,  # until an admin enables it in User Management
    )
    db.add(new_user)
    db.flush()  # assigns new_user.id without committing yet
    AuditLogger.log_action(
        db, "user", new_user.id, "register",
        new_values={"email": new_user.email, "full_name": new_user.full_name},
    )
    db.commit()
    db.refresh(new_user)

    try:
        send_welcome_email(new_user.email, new_user.full_name)
    except Exception:
        # Registration already succeeded — a failed welcome email shouldn't
        # fail the request.
        logger.exception("Failed to send welcome email")

    _notify_admins_of_new_account(db, background_tasks, new_user)
    return new_user


# Registration is unauthenticated, so cap how often it can email admins: after one alert,
# further ones are skipped for a while (admins still see the sidebar badge and the full
# list in User Management). Per process, which is enough to blunt a flood.
ADMIN_ALERT_COOLDOWN_SECONDS = 300
_last_admin_alert: float | None = None


def _now() -> float:
    return time.monotonic()


def _notify_admins_of_new_account(db: Session, background_tasks: BackgroundTasks, new_user: User) -> None:
    """Email every active user who can approve accounts, after the response is sent so
    registration doesn't wait on the mail provider. One failed send must not skip the other admins."""
    global _last_admin_alert
    now = _now()
    if _last_admin_alert is not None and now - _last_admin_alert < ADMIN_ALERT_COOLDOWN_SECONDS:
        logger.info("Skipping admin alert for %s: one was sent in the last %ss", new_user.email, ADMIN_ALERT_COOLDOWN_SECONDS)
        return
    _last_admin_alert = now
    admin_emails = [
        email for (email,) in db.query(User.email).filter(
            User.is_active.is_(True),
            User.role.has(Role.permissions.any(Permission.key == "user_management")),
        )
    ]
    frontend_url = (os.getenv("FRONTEND_URL") or "http://localhost:4200").rstrip("/")
    background_tasks.add_task(
        _send_admin_alerts, admin_emails, new_user.full_name, new_user.email, f"{frontend_url}/user-management",
    )


def _send_admin_alerts(admin_emails: list[str], name: str | None, email: str, link: str) -> None:
    for admin_email in admin_emails:
        try:
            send_admin_new_account_email(admin_email, name, email, link)
        except Exception:
            logger.exception("Failed to email admin %s about new account", admin_email)


@router.post("/login", response_model=Token)
@limiter.limit("5/minute")
def login(request: Request, credentials: UserLogin, db: Session = Depends(get_db)):
    """
    Login with email and password to get access token.

    Args:
        credentials: User login credentials (email, password)
        db: Database session

    Returns:
        JWT access token

    Raises:
        HTTPException: 401 if credentials are invalid
    """
    user = authenticate_user(db, credentials.email, credentials.password)
    if not user:
        # No matching account, or wrong password — no real user to attach
        # the log entry to, so entity_id=0 is a sentinel; the attempted
        # email is preserved in new_values so the attempt is still traceable.
        AuditLogger.log_action(
            db, "user", 0, "login_failed",
            new_values={"attempted_email": credentials.email},
        )
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect email or password",
            headers={"WWW-Authenticate": "Bearer"},
        )

    if not user.is_active:
        AuditLogger.log_action(db, "user", user.id, "login_blocked_inactive")
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Your account is not active yet. Ask an administrator to enable it.",
        )

    AuditLogger.log_action(db, "user", user.id, "login")
    db.commit()

    # Create access token (sub must be string per JWT spec)
    access_token = create_access_token(data=token_claims(user))
    return {"access_token": access_token, "token_type": "bearer"}


@router.post("/forgot-password", status_code=status.HTTP_200_OK)
@limiter.limit("5/minute")
def forgot_password(request: Request, data: ForgotPasswordRequest, db: Session = Depends(get_db)):
    """
    Request a password-reset email. Always returns the same generic message
    whether or not the email is registered, so this endpoint can't be used
    to enumerate which emails have accounts — the token is only generated
    and emailed if a matching user actually exists.
    """
    # Every attempt is audited regardless of what happens next — including
    # an unregistered email or a misconfigured mail provider — the same way
    # login_failed logs an attempted_email with no matching user (entity_id=0).
    user = db.query(User).filter(User.email == data.email).first()
    AuditLogger.log_action(
        db, "user", user.id if user else 0, "forgot_password_requested",
        new_values={"attempted_email": data.email},
    )
    db.commit()

    # If email sending is unconfigured, there's no point creating a token
    # that can never be delivered — short-circuit before creating one,
    # still returning the same generic response either way.
    if not os.getenv("MAILEROO_API_KEY") or not os.getenv("MAILEROO_FROM_EMAIL"):
        logger.error("MAILEROO_API_KEY/MAILEROO_FROM_EMAIL are not set — /auth/forgot-password cannot send reset emails")
        return {"message": "If that email is registered, a password reset link has been sent."}

    if user:
        raw_token = secrets.token_urlsafe(32)
        reset_token = PasswordResetToken(
            user_id=user.id,
            token_hash=_hash_token(raw_token),
            expires_at=datetime.utcnow() + timedelta(minutes=RESET_TOKEN_EXPIRE_MINUTES),
        )
        db.add(reset_token)
        db.commit()

        # `or` (not getenv's default arg) so an empty-string env var — set but
        # blank, not unset — still falls back instead of producing a
        # link with no domain at all.
        frontend_url = (os.getenv("FRONTEND_URL") or "http://localhost:4200").rstrip("/")
        reset_link = f"{frontend_url}/reset-password?token={raw_token}"
        try:
            send_password_reset_email(user.email, reset_link)
        except Exception:
            # Don't leak send failures to the caller — that would let
            # someone distinguish "email exists" from "email send failed".
            logger.exception("Failed to send password reset email")

    return {"message": "If that email is registered, a password reset link has been sent."}


def _end_reset_links(db: Session, user_id: int) -> None:
    """A new password makes every reset link emailed before it useless."""
    db.execute(update(PasswordResetToken).where(PasswordResetToken.user_id == user_id).values(used=True))


@router.post("/reset-password", status_code=status.HTTP_200_OK)
@limiter.limit("5/minute")
def reset_password(request: Request, data: ResetPasswordRequest, db: Session = Depends(get_db)):
    """
    Complete a password reset using the token emailed by /auth/forgot-password.

    Raises:
        HTTPException: 400 if the token is invalid, expired, or already used
        HTTPException: 422 if the new password is too short
    """
    if len(data.new_password) < 6:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Password must be at least 6 characters",
        )

    token_hash = _hash_token(data.token)
    # Atomically flip used False -> True in a single UPDATE, gated on the
    # same WHERE that defines validity, so two concurrent requests with the
    # same token can't both pass: the database serializes the row write,
    # and whichever loses the race matches zero rows here.
    result = db.execute(
        update(PasswordResetToken)
        .where(
            PasswordResetToken.token_hash == token_hash,
            PasswordResetToken.used == False,  # noqa: E712
            PasswordResetToken.expires_at >= datetime.utcnow(),
        )
        .values(used=True)
    )
    if result.rowcount == 0:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid or expired reset token",
        )

    reset_token = db.query(PasswordResetToken).filter(PasswordResetToken.token_hash == token_hash).first()
    # Guard against the row vanishing between the UPDATE above and this
    # SELECT (e.g. the user was deleted and ON DELETE CASCADE removed the
    # token too) — without this, reset_token.user_id below would raise an
    # AttributeError on None and surface as an uncontrolled 500.
    if not reset_token:
        db.rollback()
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid or expired reset token")

    user = db.get(User, reset_token.user_id)
    if not user:
        db.rollback()
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid or expired reset token")

    user.hashed_password = hash_password(data.new_password)
    _end_reset_links(db, user.id)
    AuditLogger.log_action(db, "user", user.id, "reset_password")
    db.commit()

    try:
        send_password_changed_email(user.email)
    except Exception:
        logger.exception("Failed to send password-changed confirmation email")

    return {"message": "Password updated. You can now log in with your new password."}


@router.post("/change-password", status_code=status.HTTP_200_OK)
@limiter.limit("5/minute")
def change_password(
    request: Request,
    data: ChangePasswordRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """
    Change the logged-in user's own password — requires the current
    password, no recovery code needed since the user is already
    authenticated.

    Raises:
        HTTPException: 401 if current_password is incorrect
        HTTPException: 422 if the new password is too short
    """
    if not verify_password(data.current_password, current_user.hashed_password):
        AuditLogger.log_action(db, "user", current_user.id, "change_password_failed")
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Current password is incorrect",
        )
    if len(data.new_password) < 6:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Password must be at least 6 characters",
        )

    current_user.hashed_password = hash_password(data.new_password)
    _end_reset_links(db, current_user.id)
    AuditLogger.log_action(db, "user", current_user.id, "change_password")
    db.commit()

    try:
        send_password_changed_email(current_user.email)
    except Exception:
        logger.exception("Failed to send password-changed confirmation email")

    return {"message": "Password updated."}


@router.get("/me", response_model=UserOut)
def get_me(current_user: User = Depends(get_current_user)):
    """
    Get current authenticated user's information.

    Args:
        current_user: Current authenticated user from JWT token

    Returns:
        Current user information
    """
    return current_user
