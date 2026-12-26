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
from utils import school_registration  # noqa: E402


def list_pending() -> None:
    with SessionLocal() as db:
        schools = school_registration.list_pending(db)
    if not schools:
        print("No pending school registrations.")
    for school in schools:
        print(f"{school['id']}\t{school['name']}\t{school['registrant_email'] or 'no registrant'} "
              f"(email verified: {school['email_verified']})")


def approve(school_id: int) -> None:
    with SessionLocal() as db:
        try:
            name, email = school_registration.approve(db, school_id, "command line")
        except school_registration.RegistrationError as error:
            raise SystemExit(error.message)
    print(f"Approved {name}; {email} is now its active administrator.")


def reject(school_id: int) -> None:
    with SessionLocal() as db:
        try:
            school_registration.reject(db, school_id, "command line")
        except school_registration.RegistrationError as error:
            raise SystemExit(error.message)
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
