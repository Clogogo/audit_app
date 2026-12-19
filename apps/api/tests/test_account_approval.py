"""New accounts wait for an admin; the audit log names who each user entry is about."""
import os
from unittest.mock import patch

import pytest

from database import _seed_roles_and_permissions
from models import Role, User
from utils.auth import hash_password

@pytest.fixture(autouse=True)
def _fresh_alert_cooldown():
    import routers.auth as auth
    auth._last_admin_alert = None


NEW = {"email": "new@example.com", "password": "secret123", "full_name": "Ada Obi"}


def test_a_new_account_cannot_log_in_until_enabled(anon_client, db_session):
    resp = anon_client.post("/auth/register", json=NEW)
    assert resp.status_code == 201, resp.text
    assert resp.json()["is_active"] is False

    login = anon_client.post("/auth/login", json={"email": NEW["email"], "password": NEW["password"]})
    assert login.status_code == 403
    assert "administrator" in login.json()["detail"]

    db_session.get(User, resp.json()["id"]).is_active = True
    db_session.commit()

    assert anon_client.post("/auth/login", json={"email": NEW["email"], "password": NEW["password"]}).status_code == 200


def test_the_bootstrap_admin_is_enabled_so_someone_can_enable_the_rest(anon_client, db_session):
    _seed_roles_and_permissions()
    anon_client.post("/auth/register", json=NEW)

    with patch.dict(os.environ, {"BOOTSTRAP_ADMIN_EMAIL": NEW["email"]}):
        _seed_roles_and_permissions()

    user = db_session.query(User).filter(User.email == NEW["email"]).one()
    assert user.is_active is True
    assert user.role.name == "Admin"


def test_audit_log_names_the_user(admin_client, db_session):
    named = User(email="ada@example.com", full_name="Ada Obi", hashed_password=hash_password("secret123"), is_active=True)
    unnamed = User(email="bo@example.com", hashed_password=hash_password("secret123"), is_active=True)
    db_session.add_all([named, unnamed])
    db_session.commit()
    for email, password in [("ada@example.com", "secret123"), ("bo@example.com", "secret123"), ("who@example.com", "x")]:
        admin_client.post("/auth/login", json={"email": email, "password": password})

    rows = admin_client.get("/audit-log", params={"entity_type": "user"}).json()

    assert {(r["action"], r["entity_name"]) for r in rows} == {
        ("login", "Ada Obi"), ("login", "bo@example.com"), ("login_failed", "who@example.com"),
    }


def _admin(db_session, email, active=True):
    _seed_roles_and_permissions()
    role = db_session.query(Role).filter(Role.name == "Admin").one()
    user = User(email=email, hashed_password=hash_password("secret123"), is_active=active, role_id=role.id)
    db_session.add(user)
    db_session.commit()
    return user


def test_registering_emails_every_active_admin_and_not_anyone_else(anon_client, db_session):
    _admin(db_session, "boss1@example.com")
    _admin(db_session, "boss2@example.com")
    _admin(db_session, "gone@example.com", active=False)
    db_session.add(User(email="clerk@example.com", hashed_password=hash_password("secret123"), is_active=True))
    db_session.commit()

    with patch("routers.auth.send_welcome_email"), patch("routers.auth.send_admin_new_account_email") as notify:
        assert anon_client.post("/auth/register", json=NEW).status_code == 201

    assert sorted(c.args[0] for c in notify.call_args_list) == ["boss1@example.com", "boss2@example.com"]
    to, name, email, link = notify.call_args_list[0].args
    assert (name, email) == ("Ada Obi", "new@example.com")
    assert link.endswith("/user-management")


def test_a_failed_admin_email_does_not_fail_registration_or_skip_other_admins(anon_client, db_session):
    _admin(db_session, "boss1@example.com")
    _admin(db_session, "boss2@example.com")

    with patch("routers.auth.send_welcome_email"), \
         patch("routers.auth.send_admin_new_account_email", side_effect=[RuntimeError("boom"), None]) as notify:
        resp = anon_client.post("/auth/register", json=NEW)

    assert resp.status_code == 201
    assert notify.call_count == 2


def test_an_overlong_name_is_rejected(anon_client):
    assert anon_client.post("/auth/register", json={**NEW, "full_name": "x" * 101}).status_code == 422


def test_admins_are_emailed_at_most_once_per_cooldown(anon_client, db_session):
    import routers.auth as auth
    _admin(db_session, "boss1@example.com")

    with patch("routers.auth.send_welcome_email"), patch("routers.auth.send_admin_new_account_email") as notify, \
         patch("routers.auth._now", side_effect=[1000.0, 1010.0, 1000.0 + auth.ADMIN_ALERT_COOLDOWN_SECONDS + 1]):
        for i in range(3):
            assert anon_client.post("/auth/register", json={**NEW, "email": f"new{i}@example.com"}).status_code == 201

    # the 2nd registration, 10s after the 1st, is suppressed; the 3rd is past the cooldown
    assert [c.args[2] for c in notify.call_args_list] == ["new0@example.com", "new2@example.com"]
