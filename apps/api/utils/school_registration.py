"""The application owner's review of new schools, shared by the API and the command-line script."""
from sqlalchemy.orm import Session

from models import (
    Base, PasswordResetToken, Role, RolePermission, School, SchoolDecision, SchoolMembership, User,
)
from utils.audit import AuditLogger


class RegistrationError(Exception):
    """A request that cannot be approved or rejected as asked."""

    def __init__(self, status_code: int, message: str):
        super().__init__(message)
        self.status_code = status_code
        self.message = message


def _pending_school(db: Session, school_id: int) -> School:
    # Locked until commit, so a second decision waits and then sees the first one's result.
    school = db.get(School, school_id, with_for_update=True)
    if school is None or not school.registration_pending:
        raise RegistrationError(404, "That school is not a pending registration.")
    return school


def list_pending(db: Session) -> list[dict]:
    """Every school awaiting review, oldest first, with the person who registered it."""
    db.info["school_id"] = None  # the owner reviews across schools
    rows = (
        db.query(School, User)
        .outerjoin(SchoolMembership, SchoolMembership.school_id == School.id)
        .outerjoin(User, User.id == SchoolMembership.user_id)
        .filter(School.registration_pending.is_(True))
        .order_by(School.id)
    )
    return [
        {
            "id": school.id,
            "name": school.name,
            "requested_at": school.created_at,
            "registrant_email": user.email if user else None,
            "registrant_name": user.full_name if user else None,
            "email_verified": bool(user and user.email_verified),
        }
        for school, user in rows
    ]


def approve(db: Session, school_id: int, decided_by: str) -> tuple[str, str]:
    """Activate the school and its first administrator; returns (school name, administrator email)."""
    school = _pending_school(db, school_id)
    db.info["school_id"] = school.id
    memberships = db.query(SchoolMembership).filter(SchoolMembership.school_id == school.id).all()
    if len(memberships) != 1:
        raise RegistrationError(409, "Expected exactly one first registrant; inspect this school before approving it.")
    membership = memberships[0]
    if membership.role.name != "Admin":
        raise RegistrationError(409, "The first registrant does not have the school Admin role; refusing approval.")
    if not membership.user.email_verified:
        raise RegistrationError(409, "The registrant has not verified their email address yet.")

    school.is_active = True
    school.registration_pending = False
    membership.is_active = True
    membership.user.is_active = True
    name, email = school.name, membership.user.email
    db.add(SchoolDecision(
        reviewed_school_id=school.id, school_name=name, registrant_email=email,
        decision="approved", decided_by=decided_by,
    ))
    AuditLogger.log_action(
        db, "school", school.id, "owner_approved_registration",
        new_values={"school_name": name, "registrant_email": email},
    )
    db.commit()
    return name, email


def reject(db: Session, school_id: int, decided_by: str) -> None:
    """Remove a pending claim so a legitimate registration can retry the name."""
    school = _pending_school(db, school_id)
    registrant_ids = [user_id for (user_id,) in db.query(SchoolMembership.user_id).filter(
        SchoolMembership.school_id == school.id,
    ).all()]
    db.info["school_id"] = school.id
    registrant = db.get(User, registrant_ids[0]) if registrant_ids else None
    db.add(SchoolDecision(
        reviewed_school_id=school.id, school_name=school.name,
        registrant_email=registrant.email if registrant else None,
        decision="rejected", decided_by=decided_by,
    ))
    role_ids = [role_id for (role_id,) in db.query(Role.id).filter(Role.school_id == school.id).all()]
    if role_ids:
        db.query(RolePermission).filter(RolePermission.role_id.in_(role_ids)).delete(synchronize_session=False)

    # A pending school cannot be used for tenant operations. Remove all
    # school-scoped onboarding rows, its memberships and verification
    # tokens, then release the unique school name for a legitimate retry.
    for table in reversed(Base.metadata.sorted_tables):
        if table.name != "schools" and "school_id" in table.c:
            db.execute(table.delete().where(table.c.school_id == school.id))

    for user_id in registrant_ids:
        if db.query(SchoolMembership.id).filter(SchoolMembership.user_id == user_id).first() is None:
            db.query(PasswordResetToken).filter(PasswordResetToken.user_id == user_id).delete(
                synchronize_session=False,
            )
            user = db.get(User, user_id)
            if user is not None:
                db.delete(user)
    db.delete(school)
    db.commit()
