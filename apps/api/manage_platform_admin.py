"""Grant or revoke application-owner access for an existing account.

Run from apps/api with the same DATABASE_URL used by the API:
    .venv/bin/python manage_platform_admin.py owner@example.com
    .venv/bin/python manage_platform_admin.py owner@example.com --revoke

This is deliberately an operator-only command; there is no public HTTP route
that can grant application-wide access.
"""
import argparse
from sqlalchemy import func

from dotenv import load_dotenv

load_dotenv()

from database import SessionLocal  # noqa: E402
from models import User  # noqa: E402


def main() -> None:
    parser = argparse.ArgumentParser(description="Manage FinanceAudit application-owner access")
    parser.add_argument("email", help="Email address of an existing FinanceAudit user")
    parser.add_argument("--revoke", action="store_true", help="Remove application-owner access")
    args = parser.parse_args()

    with SessionLocal() as db:
        # Compare addresses literally. LIKE treats '%' and '_' as wildcards,
        # which could otherwise grant owner access to a different account.
        user = db.query(User).filter(func.lower(User.email) == args.email.strip().lower()).first()
        if user is None:
            parser.error("No user with that email exists. Register the account first.")
        user.is_platform_admin = not args.revoke
        db.commit()
        state = "revoked from" if args.revoke else "granted"
        print(f"Application administrator access {state} for {user.email}.")


if __name__ == "__main__":
    main()
