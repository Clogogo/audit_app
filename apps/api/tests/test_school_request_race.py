"""Two decisions on one school at the same moment must not undo each other."""
import threading
from unittest.mock import patch

import pytest

from database import SessionLocal, engine
from models import Role, School, SchoolMembership, User
from utils import school_registration
from utils.school_names import normalize_school_name


@pytest.mark.skipif(engine.dialect.name != "postgresql", reason="row locks need Postgres; CI runs this")
def test_a_rejection_during_an_approval_cannot_delete_the_school():
    with SessionLocal() as db:
        db.info["school_id"] = None
        school = School(
            name="Race Academy", normalized_name=normalize_school_name("Race Academy"), slug="race-academy",
            is_active=False, registration_pending=True,
        )
        db.add(school)
        db.flush()
        role = Role(name="Admin", school_id=school.id, is_system=True)
        user = User(email="head@race.example", hashed_password="x", is_active=False, email_verified=True)
        db.add_all([role, user])
        db.flush()
        db.add(SchoolMembership(school_id=school.id, user_id=user.id, role_id=role.id, is_active=False))
        db.commit()
        school_id = school.id

    outcome = []

    def reject_from_elsewhere():
        with SessionLocal() as db:
            try:
                school_registration.reject(db, school_id, "second owner")
                outcome.append("rejected")
            except school_registration.RegistrationError as error:
                outcome.append(error.status_code)

    other = threading.Thread(target=reject_from_elsewhere)

    def reject_mid_approval(*args, **kwargs):
        other.start()
        other.join(timeout=2)  # still waiting for the approval's lock once fixed

    with patch.object(school_registration.AuditLogger, "log_action", reject_mid_approval):
        with SessionLocal() as db:
            school_registration.approve(db, school_id, "first owner")
    other.join(timeout=10)

    assert outcome == [404]
    with SessionLocal() as db:
        assert db.get(School, school_id).is_active
