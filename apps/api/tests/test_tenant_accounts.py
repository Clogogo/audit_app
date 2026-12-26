"""Sign-up, verification and new-school set-up."""
from unittest.mock import patch
from urllib.parse import parse_qs, urlparse

from database import _PERMISSION_SEEDS, _seed_roles_and_permissions
from models import AuditLog, Permission, Role, School, SchoolMembership, User
from utils.auth import hash_password

PASSWORD = "school-password-123"


def _register(client, email: str, school_name: str) -> str:
    """Register and return the emailed verification token."""
    with patch("routers.auth.send_email_verification_email") as send:
        response = client.post("/auth/register", json={
            "email": email, "password": PASSWORD, "school_name": school_name})
    assert response.status_code == 201, response.text
    return parse_qs(urlparse(send.call_args.args[1]).query)["token"][0]


def _school_roles(db, name: str) -> dict[str, Role]:
    db.info["school_id"] = None
    school = db.query(School).filter(School.name == name).one()
    return {role.name: role for role in db.query(Role).filter(Role.school_id == school.id)}


def test_verifying_an_email_needs_the_password_chosen_at_sign_up(anon_client, db_session):
    token = _register(anon_client, "victim@example.net", "Takeover Academy")

    guessed = anon_client.post("/auth/verify-email", json={"token": token, "password": "not-their-password"})
    assert guessed.status_code == 400, guessed.text
    assert not db_session.query(User).filter(User.email == "victim@example.net").one().email_verified

    # a wrong guess does not use the link up
    right = anon_client.post("/auth/verify-email", json={"token": token, "password": PASSWORD})
    assert right.status_code == 200, right.text


def test_a_new_school_does_not_copy_school_1s_custom_roles(anon_client, db_session):
    db_session.add(Role(name="Alpha Bursar", description="only ours"))
    db_session.commit()

    _register(anon_client, "new@bravo.example", "Fresh Academy")

    assert set(_school_roles(db_session, "Fresh Academy")) == {"Admin", "Accountant", "Staff"}


def test_a_permission_added_later_reaches_every_schools_admin(anon_client, db_session):
    _register(anon_client, "new@charlie.example", "Charlie Academy")
    with patch("database._PERMISSION_SEEDS", _PERMISSION_SEEDS + [("brand_new", "Brand New")]):
        _seed_roles_and_permissions()

    db_session.expire_all()
    assert "brand_new" in {p.key for p in _school_roles(db_session, "Charlie Academy")["Admin"].permissions}


def test_a_wrong_password_is_recorded_against_the_account(anon_client, db_session):
    user = User(email="known@example.net", hashed_password=hash_password(PASSWORD), is_active=True)
    db_session.add(user)
    db_session.flush()
    role = db_session.query(Role).filter(Role.name == "Staff").one()
    db_session.add(SchoolMembership(school_id=1, user_id=user.id, role_id=role.id))
    db_session.commit()

    response = anon_client.post("/auth/login", json={"email": user.email, "password": "wrong-password"})

    assert response.status_code == 401
    assert db_session.query(AuditLog).filter(AuditLog.action == "login_failed").count() == 1


def test_a_restart_does_not_restore_a_permission_a_school_removed(anon_client, db_session):
    _register(anon_client, "new@delta.example", "Delta Academy")
    accountant = _school_roles(db_session, "Delta Academy")["Accountant"]
    accountant.permissions = [p for p in accountant.permissions if p.key != "banking"]
    db_session.commit()

    _seed_roles_and_permissions()   # what every startup runs

    db_session.expire_all()
    assert "banking" not in {p.key for p in _school_roles(db_session, "Delta Academy")["Accountant"].permissions}
