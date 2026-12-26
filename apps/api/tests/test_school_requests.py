"""The application owner reviews new schools in the app and is emailed about them."""
from unittest.mock import patch
from urllib.parse import parse_qs, urlparse

from models import School, SchoolDecision, User
from utils.auth import hash_password

PASSWORD = "school-password-123"


def _register(api, email="head@new.example", school="Request Academy"):
    with patch("routers.auth.send_email_verification_email") as sent:
        response = api.post("/auth/register", json={
            "email": email, "password": PASSWORD, "full_name": "Head Teacher", "school_name": school,
        })
    assert response.status_code == 201, response.text
    token = parse_qs(urlparse(sent.call_args.args[1]).query)["token"][0]
    return token


def _verify(api, token):
    response = api.post("/auth/verify-email", json={"token": token, "password": PASSWORD})
    assert response.status_code == 200, response.text


def _school_id(db_session, name="Request Academy"):
    return db_session.query(School).filter_by(name=name).one().id


def test_only_the_application_owner_can_review_requests(client, anon_client):
    assert anon_client.get("/platform/school-requests").status_code in (401, 403)
    owner_less = User(email="teacher@mls.example", hashed_password=hash_password(PASSWORD), is_active=True)
    from main import app
    from utils.auth import get_authenticated_user
    app.dependency_overrides[get_authenticated_user] = lambda: owner_less
    try:
        assert client.get("/platform/school-requests").status_code == 403
        assert client.get("/platform/school-requests/decisions").status_code == 403
        assert client.post("/platform/school-requests/1/approve").status_code == 403
        assert client.post("/platform/school-requests/1/reject").status_code == 403
    finally:
        app.dependency_overrides.pop(get_authenticated_user, None)


def test_owner_lists_and_approves_a_confirmed_request(platform_admin_client, anon_client, db_session):
    token = _register(anon_client, "approve@new.example", "Approve Academy")
    school_id = _school_id(db_session, "Approve Academy")

    [waiting] = [r for r in platform_admin_client.get("/platform/school-requests").json() if r["id"] == school_id]
    assert waiting["id"] == school_id and waiting["name"] == "Approve Academy"
    assert waiting["registrant_email"] == "approve@new.example"
    assert waiting["email_verified"] is False
    early = platform_admin_client.post(f"/platform/school-requests/{school_id}/approve")
    assert early.status_code == 409 and "verified" in early.json()["detail"]

    _verify(anon_client, token)
    assert platform_admin_client.post(f"/platform/school-requests/{school_id}/approve").status_code == 200

    assert school_id not in [r["id"] for r in platform_admin_client.get("/platform/school-requests").json()]
    assert anon_client.post("/auth/login", json={"email": "approve@new.example", "password": PASSWORD}).status_code == 200


def test_owner_rejects_a_request_and_frees_the_name(platform_admin_client, anon_client, db_session):
    _register(anon_client, "reject@new.example", "Reject Academy")
    school_id = _school_id(db_session, "Reject Academy")

    assert platform_admin_client.post(f"/platform/school-requests/{school_id}/reject").status_code == 200

    db_session.expire_all()
    assert db_session.query(School).filter_by(name="Reject Academy").first() is None
    assert platform_admin_client.post(f"/platform/school-requests/{school_id}/reject").status_code == 404


def test_an_active_school_cannot_be_rejected(platform_admin_client, db_session):
    assert platform_admin_client.post("/platform/school-requests/1/reject").status_code == 404
    assert db_session.get(School, 1) is not None


def test_owners_are_emailed_once_the_registrant_confirms(anon_client, db_session, monkeypatch):
    db_session.add_all([
        User(email="owner@app.example", hashed_password=hash_password(PASSWORD), is_active=True, is_platform_admin=True),
        User(email="gone@app.example", hashed_password=hash_password(PASSWORD), is_active=False, is_platform_admin=True),
    ])
    db_session.commit()
    monkeypatch.setenv("FRONTEND_URL", "https://app.example")
    monkeypatch.delenv("VERCEL_SHARE_KEY", raising=False)

    with patch("routers.auth.send_school_request_email") as sent:
        token = _register(anon_client, "email@new.example", "Email Academy")
        sent.assert_not_called()
        _verify(anon_client, token)

    sent.assert_called_once_with(
        "owner@app.example", "Email Academy", "Head Teacher", "email@new.example",
        "https://app.example/school-requests",
    )


def test_joining_an_existing_school_does_not_email_the_owner(anon_client, db_session):
    with patch("routers.auth.send_school_request_email") as sent, patch("routers.auth.send_admin_new_account_email"):
        _verify(anon_client, _register(anon_client, "joiner@mls.example", "MLS"))
    sent.assert_not_called()


def test_each_decision_records_who_made_it_and_survives_a_rejection(platform_admin_client, anon_client, db_session):
    _verify(anon_client, _register(anon_client, "kept@new.example", "Kept Academy"))
    _register(anon_client, "gone@new.example", "Gone Academy")
    kept, gone = _school_id(db_session, "Kept Academy"), _school_id(db_session, "Gone Academy")

    assert platform_admin_client.post(f"/platform/school-requests/{kept}/approve").status_code == 200
    assert platform_admin_client.post(f"/platform/school-requests/{gone}/reject").status_code == 200

    db_session.expire_all()
    records = db_session.query(SchoolDecision).order_by(SchoolDecision.id).all()
    assert [(r.decision, r.school_name, r.registrant_email, r.decided_by) for r in records] == [
        ("approved", "Kept Academy", "kept@new.example", "owner@example.com"),
        ("rejected", "Gone Academy", "gone@new.example", "owner@example.com"),
    ]
    assert all(r.decided_at for r in records)

    history = platform_admin_client.get("/platform/school-requests/decisions").json()
    assert [(row["decision"], row["school_name"]) for row in history] == [
        ("rejected", "Gone Academy"), ("approved", "Kept Academy"),
    ]
    assert history[0]["decided_by"] == "owner@example.com"
    assert history[0]["registrant_email"] == "gone@new.example"
    assert history[0]["decided_at"]
