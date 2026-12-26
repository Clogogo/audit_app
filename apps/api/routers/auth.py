"""
Authentication API
User registration, login, and profile management
"""
import hashlib
import logging
import os
import re
import time
import secrets
from datetime import datetime, timedelta

from fastapi import APIRouter, BackgroundTasks, Depends, Header, HTTPException, Request, status
from sqlalchemy import update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from database import get_db, seed_new_school
from models import EmailVerificationToken, PasswordResetToken, Permission, Role, School, SchoolMembership, User
from schemas import (
    UserRegister, UserLogin, Token, UserOut,
    ForgotPasswordRequest, ResetPasswordRequest, ChangePasswordRequest,
    VerifyEmailRequest, ResendVerificationRequest,
)
from utils.auth import (
    hash_password,
    verify_password,
    authenticate_user,
    create_access_token,
    token_claims,
    get_authenticated_user,
    get_current_user,
)
from utils.audit import AuditLogger
from utils.email import (
    send_admin_new_account_email, send_email_verification_email,
    send_password_changed_email, send_password_reset_email,
    send_school_request_email,
)
from utils.rate_limit import limiter
from utils.school_names import clean_school_name, normalize_school_name

router = APIRouter(prefix="/auth", tags=["Authentication"])
logger = logging.getLogger(__name__)

RESET_TOKEN_EXPIRE_MINUTES = 30
EMAIL_VERIFICATION_EXPIRE_HOURS = 24


def _hash_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def _new_email_verification_token(db: Session, user_id: int, school_id: int, new_school_registration: bool) -> str:
    """Replace outstanding verification links and return a fresh raw token."""
    db.execute(
        update(EmailVerificationToken)
        .where(EmailVerificationToken.user_id == user_id, EmailVerificationToken.used.is_(False))
        .values(used=True)
    )
    raw_token = secrets.token_urlsafe(32)
    db.add(EmailVerificationToken(
        user_id=user_id,
        school_id=school_id,
        token_hash=_hash_token(raw_token),
        new_school_registration=new_school_registration,
        expires_at=datetime.utcnow() + timedelta(hours=EMAIL_VERIFICATION_EXPIRE_HOURS),
    ))
    return raw_token


def _frontend_link(path: str) -> str:
    """An absolute address in the web app, for use in an email."""
    frontend_url = (os.getenv("FRONTEND_URL") or "http://localhost:4200").rstrip("/")
    link = f"{frontend_url}{path}"
    # Staging only: the preview host sits behind Vercel Authentication, and this
    # shareable-link key lets the person opening the email through it.
    share_key = os.getenv("VERCEL_SHARE_KEY")
    if share_key:
        link = f"{link}{'&' if '?' in link else '?'}_vercel_share={share_key}"
    return link


def _send_email_verification(user: User, raw_token: str) -> None:
    send_email_verification_email(user.email, _frontend_link(f"/verify-email?token={raw_token}"))


def _send_school_request_alerts(owner_emails: list[str], school: str, name: str | None, email: str) -> None:
    link = _frontend_link("/school-requests")
    for owner_email in owner_emails:
        try:
            send_school_request_email(owner_email, school, name, email, link)
        except Exception:
            logger.exception("Failed to email owner %s about a new school", owner_email)


def _log_user_action_for_memberships(
    db: Session,
    user_id: int,
    action: str,
    *,
    old_values: dict | None = None,
    new_values: dict | None = None,
) -> None:
    """Write global account events to each school that has the account."""
    had_scope = "school_id" in db.info
    previous_scope = db.info.get("school_id")
    db.info["school_id"] = None
    school_ids = [
        school_id for (school_id,) in db.query(SchoolMembership.school_id)
        .filter(SchoolMembership.user_id == user_id)
        .all()
    ]
    try:
        for school_id in school_ids:
            db.info["school_id"] = school_id
            AuditLogger.log_action(
                db, "user", user_id, action,
                old_values=old_values, new_values=new_values,
            )
            db.flush()
    finally:
        if had_scope:
            db.info["school_id"] = previous_scope
        else:
            db.info.pop("school_id", None)


@router.post("/register", response_model=UserOut, status_code=201)
@limiter.limit("5/minute")
def register(
    request: Request,
    data: UserRegister,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
):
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

    school_name = clean_school_name(data.school_name)
    if len(school_name) < 2:
        raise HTTPException(status_code=422, detail="School name must contain at least two characters")
    normalized_school_name = normalize_school_name(school_name)

    # Create new user and resolve or create the school in the same transaction.
    hashed_pw = hash_password(data.password)
    new_user = User(
        email=data.email,
        hashed_password=hashed_pw,
        full_name=data.full_name,
        is_active=False,
        email_verified=False,
    )
    db.add(new_user)
    try:
        db.flush()  # assigns new_user.id without committing yet
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="An account with this email already exists.")
    school = db.query(School).filter(
        School.normalized_name == normalized_school_name,
    ).first()
    if school is not None and not school.is_active:
        db.rollback()
        raise HTTPException(status_code=409, detail="A school with this name is inactive. Contact its administrator.")
    school_created = school is None
    if school is None:
        base_slug = re.sub(r"[^a-z0-9]+", "-", school_name.casefold()).strip("-")[:100].strip("-") or "school"
        slug = base_slug
        suffix = 2
        while db.query(School.id).filter(School.slug == slug).first():
            slug = f"{base_slug}-{suffix}"
            suffix += 1
        # A newly named school is not joinable until the first registrant
        # proves control of their email address.
        school = School(
            name=school_name,
            normalized_name=normalized_school_name,
            slug=slug,
            is_active=False,
            registration_pending=True,
        )
        db.add(school)
        try:
            db.flush()
        except IntegrityError:
            db.rollback()
            raise HTTPException(
                status_code=409,
                detail="The school name was registered at the same time. Please try again.",
            )

        # The first registrant becomes active administrator only after email verification.
        db.info["school_id"] = school.id
        admin_role = seed_new_school(db)["Admin"]
        membership = SchoolMembership(
            school_id=school.id, user_id=new_user.id,
            role_id=admin_role.id, is_active=False,
        )
    else:
        db.info["school_id"] = school.id
        staff_role = db.query(Role).filter(Role.name == "Staff").first()
        if staff_role is None:
            db.rollback()
            raise HTTPException(status_code=503, detail="School roles are not initialized")
        membership = SchoolMembership(
            school_id=school.id, user_id=new_user.id,
            role_id=staff_role.id, is_active=False,
        )
    db.add(membership)
    raw_verification_token = _new_email_verification_token(
        db, new_user.id, school.id, new_school_registration=school_created,
    )
    AuditLogger.log_action(
        db, "user", new_user.id, "register",
        new_values={"email": new_user.email, "full_name": new_user.full_name},
    )
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="The school name or email was registered at the same time. Please try again.")
    db.refresh(new_user)

    try:
        _send_email_verification(new_user, raw_verification_token)
    except Exception:
        # The account and token remain persisted; the generic resend endpoint
        # can issue another link without exposing whether an address exists.
        logger.exception("Failed to send email verification link")

    if not school_created:
        _notify_admins_of_new_account(db, background_tasks, new_user, school.id)
    return new_user


@router.post("/verify-email")
@limiter.limit("10/minute")
def verify_email(
    request: Request,
    data: VerifyEmailRequest,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
):
    """Consume a one-time email link; newly registered schools await owner review."""
    token_hash = _hash_token(data.token)
    # The link alone is not enough: someone could have signed up with another
    # person's address, and that person's click would verify the wrong password.
    pending = db.query(EmailVerificationToken).filter(EmailVerificationToken.token_hash == token_hash).first()
    owner = db.get(User, pending.user_id) if pending else None
    if owner is None or not verify_password(data.password, owner.hashed_password):
        raise HTTPException(status_code=400, detail="This link or password is not valid. "
                            "If you did not choose the password, reset it first.")
    result = db.execute(
        update(EmailVerificationToken)
        .where(
            EmailVerificationToken.token_hash == token_hash,
            EmailVerificationToken.used.is_(False),
            EmailVerificationToken.expires_at >= datetime.utcnow(),
        )
        .values(used=True)
    )
    if result.rowcount == 0:
        db.rollback()
        raise HTTPException(status_code=400, detail="This verification link is invalid, expired, or already used.")

    token_row = db.query(EmailVerificationToken).filter(
        EmailVerificationToken.token_hash == token_hash,
    ).first()
    user = db.get(User, token_row.user_id) if token_row else None
    school = db.get(School, token_row.school_id) if token_row else None
    if token_row is None or user is None or school is None:
        db.rollback()
        raise HTTPException(status_code=400, detail="This verification link is invalid, expired, or already used.")

    user.email_verified = True
    db.info["school_id"] = school.id
    AuditLogger.log_action(db, "user", user.id, "email_verified")
    db.commit()
    if token_row.new_school_registration:
        # Only now can the owner act: an unconfirmed request cannot be approved.
        owner_emails = [email for (email,) in db.query(User.email).filter(
            User.is_platform_admin.is_(True), User.is_active.is_(True),
        )]
        background_tasks.add_task(
            _send_school_request_alerts, owner_emails, school.name, user.full_name, user.email,
        )
        return {"message": "Email verified. Your school registration is pending application-owner review."}
    return {"message": "Email verified. A school administrator must approve your access before you can sign in."}


@router.post("/resend-verification")
@limiter.limit("3/hour")
def resend_verification(
    request: Request,
    data: ResendVerificationRequest,
    db: Session = Depends(get_db),
):
    """Resend a verification link without revealing whether an email exists."""
    user = db.query(User).filter(User.email == data.email).first()
    if user is not None and not user.email_verified:
        previous = db.query(EmailVerificationToken).filter(
            EmailVerificationToken.user_id == user.id,
        ).order_by(EmailVerificationToken.created_at.desc()).first()
        if previous is not None:
            raw_token = _new_email_verification_token(
                db, user.id, previous.school_id, previous.new_school_registration,
            )
            db.commit()
            try:
                _send_email_verification(user, raw_token)
            except Exception:
                logger.exception("Failed to resend email verification link")
    return {"message": "If the account needs email verification, a new link has been sent."}


# Registration is unauthenticated, so cap how often it can email admins: after one alert,
# further ones are skipped for a while (admins still see the sidebar badge and the full
# list in User Management). Per process, which is enough to blunt a flood.
ADMIN_ALERT_COOLDOWN_SECONDS = 300
_last_admin_alert: dict[int, float] = {}


def _now() -> float:
    return time.monotonic()


def _notify_admins_of_new_account(
    db: Session, background_tasks: BackgroundTasks, new_user: User, school_id: int,
) -> None:
    """Email every active user who can approve accounts, after the response is sent so
    registration doesn't wait on the mail provider. One failed send must not skip the other admins."""
    now = _now()
    last = _last_admin_alert.get(school_id)
    if last is not None and now - last < ADMIN_ALERT_COOLDOWN_SECONDS:
        logger.info("Skipping admin alert for %s: one was sent in the last %ss", new_user.email, ADMIN_ALERT_COOLDOWN_SECONDS)
        return
    _last_admin_alert[school_id] = now
    admin_emails = [email for (email,) in (
        db.query(User.email)
        .join(SchoolMembership, SchoolMembership.user_id == User.id)
        .join(Role, SchoolMembership.role_id == Role.id)
        .join(Role.permissions)
        .filter(
            SchoolMembership.school_id == school_id,
            SchoolMembership.is_active.is_(True),
            User.is_active.is_(True),
            Permission.key == "user_management",
        )
    )]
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
        # unknown addresses belong to no school, so only real accounts can be recorded
        known = db.query(User).filter(User.email == credentials.email).first()
        if known:
            _log_user_action_for_memberships(db, known.id, "login_failed")
            db.commit()
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect email or password",
            headers={"WWW-Authenticate": "Bearer"},
        )

    if not user.email_verified:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Verify your email address before signing in. You can request a new verification link below.",
        )

    if not user.is_active:
        _log_user_action_for_memberships(db, user.id, "login_blocked_inactive")
        db.commit()
        awaiting_owner_review = db.query(SchoolMembership.id).join(School).filter(
            SchoolMembership.user_id == user.id,
            SchoolMembership.is_active.is_(False),
            School.is_active.is_(False),
        ).first()
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=(
                "Your school registration is awaiting application-owner approval."
                if awaiting_owner_review
                else "Your account is not active yet. Ask a school administrator to enable it."
            ),
        )

    db.info["school_id"] = None
    memberships = db.query(SchoolMembership).join(School).filter(
        SchoolMembership.user_id == user.id,
        SchoolMembership.is_active.is_(True),
        School.is_active.is_(True),
    ).all()
    if not memberships and not user.is_platform_admin:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="This account does not have access to an active school.")

    # SchoolMembership is the durable link between this globally unique email
    # account and each school. A user with one membership enters that school
    # directly; multi-school users choose from their memberships in the app.
    selected_school_id = memberships[0].school_id if len(memberships) == 1 else None
    if selected_school_id is not None:
        db.info["school_id"] = selected_school_id
        AuditLogger.log_action(db, "user", user.id, "login")
    elif memberships:
        _log_user_action_for_memberships(db, user.id, "login")
    db.commit()

    # Create access token (sub must be string per JWT spec)
    access_token = create_access_token(data=token_claims(user))
    return {"access_token": access_token, "token_type": "bearer", "school_id": selected_school_id}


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
    if user:
        _log_user_action_for_memberships(
            db, user.id, "forgot_password_requested",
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
    _log_user_action_for_memberships(db, user.id, "reset_password")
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
def get_me(
    current_user: User = Depends(get_authenticated_user),
    db: Session = Depends(get_db),
    x_school_id: int | None = Header(default=None, alias="X-School-ID"),
):
    """
    Get current authenticated user's information.

    Args:
        current_user: Current authenticated user from JWT token

    Returns:
        Current user information
    """
    # This endpoint exposes only the caller's own account. When a school
    # header is present, return that school's role for frontend permissions.
    db.info["school_id"] = None
    membership = None
    if x_school_id is None:
        memberships = db.query(SchoolMembership).join(School).filter(
            SchoolMembership.user_id == current_user.id,
            SchoolMembership.is_active.is_(True),
            School.is_active.is_(True),
        ).all()
        if len(memberships) == 1:
            membership = memberships[0]
            db.info["school_id"] = membership.school_id
    else:
        membership = db.query(SchoolMembership).join(School).filter(
            SchoolMembership.user_id == current_user.id,
            SchoolMembership.school_id == x_school_id,
            SchoolMembership.is_active.is_(True),
            School.is_active.is_(True),
        ).first()
        if membership is None:
            raise HTTPException(status_code=403, detail="You do not have access to this school")
        db.info["school_id"] = membership.school_id
    return {
        "id": current_user.id,
        "email": current_user.email,
        "full_name": current_user.full_name,
        # Application owners may have no tenant membership at all. Their
        # account status is still meaningful for the platform-only routes.
        "is_active": current_user.is_active and (
            membership.is_active if membership else current_user.is_platform_admin
        ),
        "is_platform_admin": current_user.is_platform_admin,
        "role": membership.role if membership else None,
        "created_at": current_user.created_at,
    }
