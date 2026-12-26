"""List and approve verified new-school registrations.

Run from apps/api using the same DATABASE_URL as the API:
    .venv/bin/python manage_school_registration.py list-pending
    .venv/bin/python manage_school_registration.py approve SCHOOL_ID
    .venv/bin/python manage_school_registration.py reject SCHOOL_ID --confirm

Approval is intentionally an operator action. Review the school name and
registrant with the institution before activating its first administrator.
"""
import argparse

from dotenv import load_dotenv

load_dotenv()

from database import SessionLocal  # noqa: E402
from models import Base, PasswordResetToken, Role, RolePermission, School, SchoolMembership, User  # noqa: E402
from utils.audit import AuditLogger  # noqa: E402


def list_pending() -> None:
    with SessionLocal() as db:
        schools = db.query(School).filter(School.registration_pending.is_(True)).order_by(School.id).all()
        if not schools:
            print("No pending school registrations.")
            return
        for school in schools:
            memberships = db.query(SchoolMembership).filter(
                SchoolMembership.school_id == school.id,
            ).all()
            registrants = [
                f"{membership.user.email} (email verified: {membership.user.email_verified})"
                for membership in memberships
            ]
            print(f"{school.id}\t{school.name}\t{', '.join(registrants) or 'no registrant'}")


def approve(school_id: int) -> None:
    with SessionLocal() as db:
        school = db.get(School, school_id)
        if school is None:
            raise SystemExit(f"No school with id {school_id} exists.")
        if not school.registration_pending:
            raise SystemExit(f"{school.name} is not a pending registration.")

        db.info["school_id"] = school.id
        memberships = db.query(SchoolMembership).filter(
            SchoolMembership.school_id == school.id,
        ).all()
        if len(memberships) != 1:
            raise SystemExit("Expected exactly one first registrant; inspect this school before approving it.")
        membership = memberships[0]
        if membership.role.name != "Admin":
            raise SystemExit("The first registrant does not have the school Admin role; refusing approval.")
        if not membership.user.email_verified:
            raise SystemExit("The registrant has not verified their email address yet.")

        # This command is the application-owner approval gate. Confirm the
        # registrant is authorized by the school before running it.
        db.info["school_id"] = school.id
        school.is_active = True
        school.registration_pending = False
        membership.is_active = True
        membership.user.is_active = True
        AuditLogger.log_action(
            db,
            "school",
            school.id,
            "owner_approved_registration",
            new_values={"school_name": school.name, "registrant_email": membership.user.email},
        )
        db.commit()
        print(f"Approved {school.name}; {membership.user.email} is now its active administrator.")


def reject(school_id: int) -> None:
    """Remove a pending claim so a legitimate registration can retry the name."""
    with SessionLocal() as db:
        school = db.get(School, school_id)
        if school is None or not school.registration_pending:
            raise SystemExit("That school is not a pending registration.")

        registrant_ids = [user_id for (user_id,) in db.query(SchoolMembership.user_id).filter(
            SchoolMembership.school_id == school.id,
        ).all()]
        db.info["school_id"] = school.id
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
            still_has_membership = db.query(SchoolMembership.id).filter(
                SchoolMembership.user_id == user_id,
            ).first()
            if still_has_membership is None:
                db.query(PasswordResetToken).filter(PasswordResetToken.user_id == user_id).delete(
                    synchronize_session=False,
                )
                user = db.get(User, user_id)
                if user is not None:
                    db.delete(user)
        db.delete(school)
        db.commit()
        print(f"Rejected pending registration {school_id}; the school name is available again.")


def main() -> None:
    parser = argparse.ArgumentParser(description="Review FinanceAudit school registrations")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("list-pending", help="List inactive schools and their first registrants")
    approve_parser = commands.add_parser("approve", help="Approve a school after verifying the registrant")
    approve_parser.add_argument("school_id", type=int)
    reject_parser = commands.add_parser("reject", help="Remove an unapproved claim and release its school name")
    reject_parser.add_argument("school_id", type=int)
    reject_parser.add_argument("--confirm", action="store_true", help="Confirm removal of the pending registration")
    args = parser.parse_args()
    if args.command == "list-pending":
        list_pending()
    elif args.command == "approve":
        approve(args.school_id)
    elif args.command == "reject":
        if not args.confirm:
            parser.error("reject is destructive; pass --confirm after reviewing the pending registration")
        reject(args.school_id)


if __name__ == "__main__":
    main()
