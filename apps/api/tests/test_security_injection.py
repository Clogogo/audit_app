"""User text must stay text in generated PDFs/spreadsheets, and a password
change must end every outstanding reset link."""
import hashlib
import io
from datetime import date, datetime, timedelta
from unittest.mock import patch

from openpyxl import load_workbook

from models import BankStatement, PasswordResetToken, Role, SchoolMembership, Transaction, User
from utils.auth import hash_password


def _add_expense(db_session, **fields):
    values = dict(type="expense", amount=500.0, currency="NGN", category="Fuel",
                  description="Diesel", date=date(2026, 3, 1))
    db_session.add(Transaction(**{**values, **fields}))
    db_session.commit()


def test_audit_report_treats_markup_in_text_as_text(client, db_session):
    url = "http://example.invalid/probe"
    _add_expense(db_session, description=f'TRF <img src="{url}" width="1" height="1"/>')
    _add_expense(db_session, description="PAYMENT <b FROM X")

    # Block outbound connection attempts at the socket boundary. This keeps
    # the test deterministic and proves report rendering treats text as text.
    with patch("socket.socket.connect", side_effect=AssertionError("report renderer attempted network access")):
        resp = client.get("/reports/audit-report", params={"opinion": "qualified", "qualification_note": "a <b unclosed"})

    assert resp.status_code == 200, resp.text


def test_reconciliation_pdf_treats_bank_name_as_text(client, db_session):
    stmt = BankStatement(bank_name="Acme <b unclosed", file_path="s.csv", file_type="csv")
    db_session.add(stmt)
    db_session.commit()

    resp = client.get(f"/reconcile/{stmt.id}/export", params={"format": "pdf"})

    assert resp.status_code == 200, resp.text


def test_financial_statements_workbook_has_no_formulas_from_user_text(client, db_session):
    _add_expense(db_session, category='=HYPERLINK("https://evil.example","Fuel")')

    resp = client.get("/financial-statements/computed/download",
                      params={"start_date": "2026-01-01", "end_date": "2026-12-31"})

    assert resp.status_code == 200, resp.text
    cells = [c for ws in load_workbook(io.BytesIO(resp.content)) for row in ws.iter_rows() for c in row]
    assert any("HYPERLINK" in str(c.value) for c in cells), "the category should still be listed"
    assert [c.value for c in cells if c.data_type == "f"] == []


def _user_with_reset_links(db_session, *raw_tokens):
    user = User(email="links@example.com", hashed_password=hash_password("oldpass123"), is_active=True)
    db_session.add(user)
    db_session.commit()
    staff_role = db_session.query(Role).filter_by(name="Staff").one()
    db_session.add(SchoolMembership(school_id=1, user_id=user.id, role_id=staff_role.id))
    db_session.commit()
    for raw in raw_tokens:
        db_session.add(PasswordResetToken(
            user_id=user.id, token_hash=hashlib.sha256(raw.encode()).hexdigest(),
            expires_at=datetime.utcnow() + timedelta(minutes=30),
        ))
    db_session.commit()


def _reset(client, token):
    return client.post("/auth/reset-password", json={"token": token, "new_password": "brandnewpass123"})


def test_using_one_reset_link_ends_the_others(anon_client, db_session):
    _user_with_reset_links(db_session, "first", "second")

    assert _reset(anon_client, "second").status_code == 200
    assert _reset(anon_client, "first").status_code == 400


def test_changing_the_password_ends_outstanding_reset_links(anon_client, db_session):
    _user_with_reset_links(db_session, "pending")
    token = anon_client.post("/auth/login", json={"email": "links@example.com", "password": "oldpass123"}).json()["access_token"]

    changed = anon_client.post("/auth/change-password", headers={"Authorization": f"Bearer {token}"},
                               json={"current_password": "oldpass123", "new_password": "changedpass123"})

    assert changed.status_code == 200, changed.text
    assert _reset(anon_client, "pending").status_code == 400
