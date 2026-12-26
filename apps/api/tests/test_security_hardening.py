"""Fixes from the 2026-12 security review."""
from io import BytesIO
from unittest.mock import patch

from fastapi import UploadFile
from fastapi.testclient import TestClient
from starlette.requests import Request

from main import app, docs_settings
from models import Role, SchoolMembership, Transaction, User
from routers import llm_bank_statements
from utils.auth import hash_password
from utils.csv_safe import csv_safe
from utils.rate_limit import client_ip


def test_uploaded_statement_cannot_escape_the_upload_folder(tmp_path, monkeypatch):
    monkeypatch.setattr(llm_bank_statements, "UPLOAD_DIR", tmp_path / "uploads")
    upload = UploadFile(BytesIO(b"%PDF"), filename="../../escaped.pdf")

    saved = llm_bank_statements._save_uploaded_file(upload)

    assert saved.startswith(str(tmp_path / "uploads" / "bank_statements"))
    assert ".." not in saved and saved.endswith(".pdf")
    assert not (tmp_path / "escaped.pdf").exists()


def test_oversized_statement_uploads_are_refused(client, monkeypatch):
    monkeypatch.setattr("utils.uploads.MAX_UPLOAD_BYTES", 10)
    big = ("s.pdf", b"x" * 11, "application/pdf")

    for url, data in [("/bank-statements", {"bank_name": "GTB"}),
                      ("/bank-statements-llm/parse", {}),
                      ("/bank-statements-llm/upload", {})]:
        resp = client.post(url, files={"file": big}, data=data)
        assert resp.status_code == 413, f"{url}: {resp.status_code} {resp.text}"


def _request(headers: dict) -> Request:
    return Request({"type": "http", "client": ("10.0.0.1", 1),
                    "headers": [(k.lower().encode(), v.encode()) for k, v in headers.items()]})


def test_rate_limit_key_ignores_a_spoofed_forwarded_for():
    assert client_ip(_request({"CF-Connecting-IP": "1.2.3.4", "X-Forwarded-For": "9.9.9.9"})) == "1.2.3.4"
    assert client_ip(_request({})) == "10.0.0.1"


def test_register_refuses_a_short_password(anon_client):
    resp = anon_client.post("/auth/register", json={"email": "short@example.com", "password": "12345"})
    assert resp.status_code == 422


def _login(client, email, password) -> dict:
    token = client.post("/auth/login", json={"email": email, "password": password}).json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


def test_changing_the_password_ends_other_sessions(anon_client, db_session):
    user = User(email="s@example.com", hashed_password=hash_password("first-pass"), is_active=True, email_verified=True)
    db_session.add(user)
    db_session.commit()
    staff_role = db_session.query(Role).filter_by(name="Staff").one()
    db_session.add(SchoolMembership(school_id=1, user_id=user.id, role_id=staff_role.id))
    db_session.commit()
    stolen = _login(anon_client, "s@example.com", "first-pass")
    mine = _login(anon_client, "s@example.com", "first-pass")
    assert anon_client.get("/auth/me", headers=stolen).status_code == 200

    anon_client.post("/auth/change-password", headers=mine,
                     json={"current_password": "first-pass", "new_password": "second-pass"})

    assert anon_client.get("/auth/me", headers=stolen).status_code == 401
    assert anon_client.get("/auth/me", headers=_login(anon_client, "s@example.com", "second-pass")).status_code == 200


def test_docs_are_hidden_only_on_render():
    assert docs_settings({}) == {}
    assert docs_settings({"RENDER": "true"}) == {"docs_url": None, "redoc_url": None, "openapi_url": None}


def test_csv_safe_defuses_formulas_and_leaves_the_rest():
    for bad in ("=1+1", "+cmd", "-2+3", "@SUM(A1)", "\t=1", "\r=1"):
        assert csv_safe(bad) == "'" + bad
    assert csv_safe("School fees") == "School fees"
    assert csv_safe(-5.0) == -5.0
    assert csv_safe(None) is None


def test_exports_do_not_carry_formulas(client, db_session):
    from datetime import date
    db_session.add(Transaction(type="expense", amount=1, currency="NGN", category="=cat",
                               description="=HYPERLINK(1)", vendor="+vendor", date=date(2026, 1, 1)))
    db_session.commit()

    text = client.get("/reports/export?format=csv").text

    assert "'=HYPERLINK(1)" in text and "'+vendor" in text and "'=cat" in text
