"""New school names stay inactive until email and owner review are complete."""
from urllib.parse import parse_qs, urlparse
from unittest.mock import patch

from models import School, SchoolMembership, User


def test_new_school_waits_for_verified_email_and_owner_approval(anon_client, db_session):
    payload = {
        "email": "registrant@school.example",
        "password": "school-password-123",
        "full_name": "School Registrant",
        "school_name": "Pending Test Academy",
    }
    with patch("routers.auth.send_email_verification_email") as send_email:
        response = anon_client.post("/auth/register", json=payload)

    assert response.status_code == 201, response.text
    user = db_session.get(User, response.json()["id"])
    school = db_session.query(School).filter_by(name="Pending Test Academy").one()
    membership = db_session.query(SchoolMembership).filter_by(school_id=school.id, user_id=user.id).one()
    assert not school.is_active
    assert school.registration_pending
    assert not user.is_active
    assert not membership.is_active

    link = send_email.call_args.args[1]
    raw_token = parse_qs(urlparse(link).query)["token"][0]
    verified = anon_client.post("/auth/verify-email", json={"token": raw_token, "password": payload["password"]})
    assert verified.status_code == 200, verified.text
    db_session.expire_all()
    user = db_session.get(User, user.id)
    school = db_session.get(School, school.id)
    membership = db_session.query(SchoolMembership).filter_by(school_id=school.id, user_id=user.id).one()
    assert user.email_verified
    assert not user.is_active
    assert not school.is_active
    assert not membership.is_active

    login = anon_client.post("/auth/login", json={"email": payload["email"], "password": payload["password"]})
    assert login.status_code == 403
    assert "application-owner" in login.json()["detail"]

    from manage_school_registration import approve

    db_session.commit()
    approve(school.id)
    db_session.expire_all()
    assert db_session.get(School, school.id).is_active
    assert not db_session.get(School, school.id).registration_pending
    assert db_session.get(User, user.id).is_active
    assert db_session.query(SchoolMembership).filter_by(school_id=school.id, user_id=user.id).one().is_active
    assert anon_client.post("/auth/login", json={"email": payload["email"], "password": payload["password"]}).status_code == 200

    reused = anon_client.post("/auth/verify-email", json={"token": raw_token, "password": payload["password"]})
    assert reused.status_code == 400


def test_owner_can_reject_a_pending_claim_and_release_the_name(anon_client, db_session):
    payload = {
        "email": "claimant@example.net",
        "password": "school-password-123",
        "school_name": "Rejected Test Academy",
    }
    with patch("routers.auth.send_email_verification_email"):
        response = anon_client.post("/auth/register", json=payload)
    assert response.status_code == 201, response.text
    school = db_session.query(School).filter_by(name=payload["school_name"]).one()
    user_id = response.json()["id"]

    from manage_school_registration import reject

    db_session.commit()
    reject(school.id)
    db_session.expire_all()
    assert db_session.query(School).filter_by(name=payload["school_name"]).first() is None
    assert db_session.get(User, user_id) is None

    with patch("routers.auth.send_email_verification_email"):
        retry = anon_client.post("/auth/register", json={**payload, "email": "legitimate@example.net"})
    assert retry.status_code == 201, retry.text


def test_school_names_are_unique_after_unicode_whitespace_normalization(anon_client, db_session):
    payload = {
        "email": "first-claim@example.net",
        "password": "school-password-123",
        "school_name": "Café   Academy",
    }
    with patch("routers.auth.send_email_verification_email"):
        first = anon_client.post("/auth/register", json=payload)
        duplicate = anon_client.post("/auth/register", json={
            **payload,
            "email": "second-claim@example.net",
            "school_name": "Cafe\u0301 Academy",
        })

    assert first.status_code == 201, first.text
    assert duplicate.status_code == 409
    assert db_session.query(School).filter(School.normalized_name == "café academy").count() == 1
