"""Tests for the security hardening pass: every router now requires a
logged-in user, forgot/reset-password use an emailed single-use token, and
change-password requires the current password."""
import hashlib
from datetime import datetime, timedelta
from unittest.mock import patch

import pytest

from models import PasswordResetToken, Role, SchoolMembership, User
from utils.auth import create_access_token, hash_password, token_claims


def test_anonymous_request_to_protected_route_is_rejected(anon_client):
    # No Authorization header at all — should be rejected, not served.
    resp = anon_client.get("/transactions/summary")
    assert resp.status_code in (401, 403)


def test_anonymous_request_to_payroll_is_rejected(anon_client):
    resp = anon_client.get("/payroll/compute", params={"year": 2026, "month": 1})
    assert resp.status_code in (401, 403)


def test_anonymous_request_to_staff_directory_is_rejected(anon_client):
    resp = anon_client.get("/staff-directory/")
    assert resp.status_code in (401, 403)


def test_auth_me_still_requires_auth_but_other_auth_routes_dont(anon_client):
    # /auth/login, /auth/register, /auth/forgot-password must stay reachable
    # without a token (you can't log in if logging in itself requires login).
    resp = anon_client.post("/auth/login", json={"email": "nobody@example.com", "password": "wrong"})
    assert resp.status_code == 401  # rejected for bad credentials, not for being anonymous

    resp = anon_client.get("/auth/me")
    assert resp.status_code in (401, 403)


def test_register_succeeds_without_an_invite_code(anon_client, db_session):
    resp = anon_client.post("/auth/register", json={
        "email": "newuser2@example.com", "password": "secret123", "school_name": "MLS",
    })
    assert resp.status_code == 201, resp.text


def test_register_rejects_a_duplicate_email(anon_client, db_session):
    resp = anon_client.post("/auth/register", json={
        "email": "dupeuser@example.com", "password": "secret123", "school_name": "MLS",
    })
    assert resp.status_code == 201, resp.text

    resp = anon_client.post("/auth/register", json={
        "email": "dupeuser@example.com", "password": "secret123", "school_name": "MLS",
    })
    assert resp.status_code == 400


def test_register_sends_email_verification_link(anon_client, db_session):
    with patch("routers.auth.send_email_verification_email") as mock_send:
        resp = anon_client.post("/auth/register", json={
            "email": "newuser3@example.com", "password": "secret123", "school_name": "MLS",
        })
        assert resp.status_code == 201
        assert mock_send.call_count == 1
        assert mock_send.call_args[0][0] == "newuser3@example.com"


def test_register_succeeds_even_if_verification_email_fails(anon_client, db_session):
    with patch("routers.auth.send_email_verification_email", side_effect=RuntimeError("send failed")):
        resp = anon_client.post("/auth/register", json={
            "email": "newuser4@example.com", "password": "secret123", "school_name": "MLS",
        })
        assert resp.status_code == 201, resp.text


@pytest.mark.parametrize(
    "missing_env",
    [
        {"MAILEROO_API_KEY": ""},
        {"MAILEROO_FROM_EMAIL": ""},
        {"MAILEROO_API_KEY": "", "MAILEROO_FROM_EMAIL": ""},
    ],
    ids=["missing_api_key", "missing_from_email", "missing_both"],
)
def test_forgot_password_short_circuits_without_creating_a_token_when_email_unconfigured(anon_client, db_session, missing_env):
    user = User(email="unconfigured@example.com", hashed_password=hash_password("oldpass123"), is_active=True)
    db_session.add(user)
    db_session.commit()

    with patch.dict("os.environ", missing_env):
        resp = anon_client.post("/auth/forgot-password", json={"email": "unconfigured@example.com"})

    assert resp.status_code == 200
    assert db_session.query(PasswordResetToken).filter(PasswordResetToken.user_id == user.id).count() == 0


def test_forgot_password_gives_same_response_whether_or_not_email_exists(anon_client, db_session):
    # Must not be usable to enumerate which emails have accounts.
    user = User(email="exists3@example.com", hashed_password=hash_password("oldpass123"), is_active=True)
    db_session.add(user)
    db_session.commit()

    with patch("routers.auth.send_password_reset_email"):
        resp_known = anon_client.post("/auth/forgot-password", json={"email": "exists3@example.com"})
        resp_unknown = anon_client.post("/auth/forgot-password", json={"email": "doesnotexist@example.com"})

    assert resp_known.status_code == resp_unknown.status_code == 200
    assert resp_known.json() == resp_unknown.json()


def test_forgot_password_creates_token_and_emails_it_only_for_known_email(anon_client, db_session):
    user = User(email="exists4@example.com", hashed_password=hash_password("oldpass123"), is_active=True)
    db_session.add(user)
    db_session.commit()

    with patch("routers.auth.send_password_reset_email") as mock_send:
        anon_client.post("/auth/forgot-password", json={"email": "exists4@example.com"})
        assert mock_send.call_count == 1
        assert mock_send.call_args[0][0] == "exists4@example.com"

    tokens = db_session.query(PasswordResetToken).filter(PasswordResetToken.user_id == user.id).all()
    assert len(tokens) == 1
    assert tokens[0].used is False


def test_forgot_password_link_has_a_domain_even_when_frontend_url_is_blank_not_unset(anon_client, db_session):
    # FRONTEND_URL set but empty (vs. truly unset) must still fall back —
    # os.getenv's default arg only kicks in when the var is unset.
    user = User(email="exists8@example.com", hashed_password=hash_password("oldpass123"), is_active=True)
    db_session.add(user)
    db_session.commit()

    with patch.dict("os.environ", {"FRONTEND_URL": ""}):
        with patch("routers.auth.send_password_reset_email") as mock_send:
            resp = anon_client.post("/auth/forgot-password", json={"email": "exists8@example.com"})
            assert resp.status_code == 200, resp.text
            assert mock_send.call_count == 1
            reset_link = mock_send.call_args[0][1]
            assert reset_link.startswith("http://localhost:4200/reset-password?token=")

    with patch("routers.auth.send_password_reset_email") as mock_send:
        anon_client.post("/auth/forgot-password", json={"email": "doesnotexist@example.com"})
        assert mock_send.call_count == 0


def test_reset_password_succeeds_with_valid_token(anon_client, db_session):
    user = User(email="exists5@example.com", hashed_password=hash_password("oldpass123"), is_active=True, email_verified=True)
    db_session.add(user)
    db_session.commit()
    staff_role = db_session.query(Role).filter_by(name="Staff").one()
    db_session.add(SchoolMembership(school_id=1, user_id=user.id, role_id=staff_role.id))
    db_session.commit()

    raw_token = "a-valid-raw-token"
    reset_token = PasswordResetToken(
        user_id=user.id,
        token_hash=hashlib.sha256(raw_token.encode()).hexdigest(),
        expires_at=datetime.utcnow() + timedelta(minutes=30),
    )
    db_session.add(reset_token)
    db_session.commit()

    resp = anon_client.post("/auth/reset-password", json={"token": raw_token, "new_password": "brandnewpass123"})
    assert resp.status_code == 200, resp.text

    # Old password no longer works, new one does.
    assert anon_client.post("/auth/login", json={"email": "exists5@example.com", "password": "oldpass123"}).status_code == 401
    assert anon_client.post("/auth/login", json={"email": "exists5@example.com", "password": "brandnewpass123"}).status_code == 200

    # Token is single-use.
    resp2 = anon_client.post("/auth/reset-password", json={"token": raw_token, "new_password": "anotherpass123"})
    assert resp2.status_code == 400


def test_reset_password_sends_confirmation_email(anon_client, db_session):
    user = User(email="exists7@example.com", hashed_password=hash_password("oldpass123"), is_active=True)
    db_session.add(user)
    db_session.commit()

    raw_token = "another-valid-token"
    reset_token = PasswordResetToken(
        user_id=user.id,
        token_hash=hashlib.sha256(raw_token.encode()).hexdigest(),
        expires_at=datetime.utcnow() + timedelta(minutes=30),
    )
    db_session.add(reset_token)
    db_session.commit()

    with patch("routers.auth.send_password_changed_email") as mock_send:
        resp = anon_client.post("/auth/reset-password", json={"token": raw_token, "new_password": "brandnewpass123"})
        assert resp.status_code == 200
        assert mock_send.call_count == 1
        assert mock_send.call_args[0][0] == "exists7@example.com"


def test_reset_password_rejects_unknown_or_expired_token(anon_client, db_session):
    resp = anon_client.post("/auth/reset-password", json={"token": "never-issued", "new_password": "newpass123"})
    assert resp.status_code == 400

    user = User(email="exists6@example.com", hashed_password=hash_password("oldpass123"), is_active=True)
    db_session.add(user)
    db_session.commit()
    raw_token = "an-expired-token"
    expired = PasswordResetToken(
        user_id=user.id,
        token_hash=hashlib.sha256(raw_token.encode()).hexdigest(),
        expires_at=datetime.utcnow() - timedelta(minutes=1),
    )
    db_session.add(expired)
    db_session.commit()

    resp = anon_client.post("/auth/reset-password", json={"token": raw_token, "new_password": "newpass123"})
    assert resp.status_code == 400


def test_change_password_rejects_wrong_current_password(client):
    resp = client.post("/auth/change-password", json={
        "current_password": "not-the-real-password", "new_password": "newpass123",
    })
    assert resp.status_code == 401


def test_change_password_succeeds_with_correct_current_password(client):
    # _fake_current_user in conftest.py sets the password to "test-password-123"
    resp = client.post("/auth/change-password", json={
        "current_password": "test-password-123", "new_password": "newpass456",
    })
    assert resp.status_code == 200, resp.text


def test_change_password_sends_confirmation_email(client):
    with patch("routers.auth.send_password_changed_email") as mock_send:
        resp = client.post("/auth/change-password", json={
            "current_password": "test-password-123", "new_password": "newpass456",
        })
        assert resp.status_code == 200
        assert mock_send.call_count == 1
        assert mock_send.call_args[0][0] == "test@example.com"


def test_deactivating_a_user_immediately_revokes_their_existing_token(anon_client, db_session):
    # get_current_user must re-check is_active on every request, not just at
    # login — otherwise an admin deactivating a user has no real effect
    # until that user's token happens to expire on its own.
    user = User(email="revoke-test@example.com", hashed_password=hash_password("secret123"), is_active=True)
    db_session.add(user)
    db_session.commit()
    token = create_access_token(data=token_claims(user))
    headers = {"Authorization": f"Bearer {token}"}

    resp = anon_client.get("/auth/me", headers=headers)
    assert resp.status_code == 200

    user.is_active = False
    db_session.commit()

    resp = anon_client.get("/auth/me", headers=headers)
    assert resp.status_code == 401
