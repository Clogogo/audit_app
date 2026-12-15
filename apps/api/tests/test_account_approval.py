"""New accounts wait for an admin; the audit log names who each user entry is about."""
import os
from unittest.mock import patch

from database import _seed_roles_and_permissions
from models import Role, User
from utils.auth import hash_password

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
