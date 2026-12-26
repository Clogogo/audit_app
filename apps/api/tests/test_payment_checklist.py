"""Fee payments are complete only when bank-verified, given to a student and receipted."""
from datetime import date

from fastapi.testclient import TestClient

from database import SessionLocal
from main import app
from models import BankStatement, BankTransaction, Term, Transaction
from tests.test_tenant_isolation import two_schools  # noqa: F401  (fixture)

JPEG = b"\xff\xd8\xff" + b"receipt"


def _income(db, amount=25000.0, day=date(2026, 9, 10), verified=True, description="Fees"):
    tx = Transaction(type="income", amount=amount, currency="NGN", category="School Fees",
                     description=description, date=day)
    db.add(tx)
    db.flush()
    if verified:
        statement = BankStatement(bank_name="Test Bank", file_type="csv")
        db.add(statement)
        db.flush()
        db.add(BankTransaction(statement_id=statement.id, date=day, description=description, amount=amount,
                               transaction_type="credit", matched_transaction_id=tx.id, match_status="matched"))
    db.commit()
    return tx


def _term(db, name="First Term", start=date(2026, 9, 1), end=date(2026, 12, 15), number=1):
    term = Term(name=name, term_number=number, academic_year=2026, start_date=start, end_date=end)
    db.add(term)
    db.commit()
    return term


def _payment(client, db, verified=True, name="Ada Obi", **income):
    term = db.query(Term).filter(Term.name == "First Term").first() or _term(db)
    student = client.post("/students/", json={"name": name}).json()
    enrollment = client.post(f"/students/{student['id']}/enrollments",
                             json={"term_id": term.id, "class_code": "N1"}).json()
    tx = _income(db, verified=verified, **income)
    resp = client.post(f"/students/{student['id']}/payments", json={
        "enrollment_id": enrollment["id"], "transaction_id": tx.id, "payment_type": "school_fee"})
    assert resp.status_code == 201, resp.text
    return resp.json()["id"], tx


def _upload(client, payment_id, number="000001", content=JPEG):
    return client.post(f"/payment-checklist/{payment_id}/receipt", data={"receipt_number": number},
                       files={"file": ("receipt.jpg", content, "image/jpeg")})


def _rows(client, **params):
    resp = client.get("/payment-checklist", params=params)
    assert resp.status_code == 200, resp.text
    return resp.json()


def test_payment_is_complete_only_after_its_receipt_is_uploaded(client, db_session):
    payment_id, _ = _payment(client, db_session)

    (row,) = _rows(client)
    assert (row["student_name"], row["verified"], row["receipt_number"], row["complete"]) == ("Ada Obi", True, None, False)

    assert _upload(client, payment_id, " 000123 ").status_code == 200
    (row,) = _rows(client)
    assert (row["receipt_number"], row["complete"]) == ("000123", True)

    image = client.get(f"/payment-checklist/{payment_id}/receipt")
    assert image.content == JPEG
    assert image.headers["content-type"] == "image/jpeg"


def test_money_with_no_bank_line_is_not_verified(client, db_session):
    payment_id, _ = _payment(client, db_session, verified=False)
    _upload(client, payment_id)

    (row,) = _rows(client)
    assert (row["verified"], row["complete"]) == (False, False)


def test_income_with_no_student_is_listed(client, db_session):
    _income(db_session, description="Who paid this")

    (row,) = _rows(client)
    assert (row["payment_id"], row["student_name"], row["verified"], row["complete"]) == (None, None, True, False)


def test_receipt_number_cannot_be_used_twice(client, db_session):
    first, _ = _payment(client, db_session)
    second, _ = _payment(client, db_session, name="Bola Ade", amount=30000.0)
    _upload(client, first, "000001")

    resp = _upload(client, second, "000001")

    assert resp.status_code == 409
    assert "000001" in resp.json()["detail"]
    assert _upload(client, first, "000001").status_code == 200  # replacing its own photo is fine


def test_receipt_must_be_a_photo_with_a_number(client, db_session):
    payment_id, _ = _payment(client, db_session)

    assert _upload(client, payment_id, content=b"%PDF-1.4").status_code == 400
    assert _upload(client, payment_id, "   ").status_code == 400
    assert _upload(client, payment_id, content=JPEG + b"x" * (1024 * 1024)).status_code == 413
    assert _upload(client, 999999).status_code == 404
    assert client.get(f"/payment-checklist/{payment_id}/receipt").status_code == 404


def test_checklist_can_be_limited_to_a_term_and_lists_unfinished_first(client, db_session):
    done, _ = _payment(client, db_session, day=date(2026, 10, 1))
    _upload(client, done)
    _income(db_session, amount=500.0, day=date(2026, 9, 2))
    _income(db_session, amount=999.0, day=date(2027, 2, 1))
    term = db_session.query(Term).one()

    rows = _rows(client, term_id=term.id)

    assert [(r["amount"], r["complete"]) for r in rows] == [(500.0, False), (25000.0, True)]


def test_another_school_cannot_see_or_change_receipts(two_schools):
    alpha, bravo, _ = two_schools
    client = TestClient(app)
    client.headers.update(alpha)
    with SessionLocal() as db:
        db.info["school_id"] = 1
        payment_id, _ = _payment(client, db, name="Alpha Pupil")
    assert _upload(client, payment_id).status_code == 200

    client.headers.update(bravo)

    assert "Alpha Pupil" not in client.get("/payment-checklist").text
    assert client.get(f"/payment-checklist/{payment_id}/receipt").status_code == 404
    assert _upload(client, payment_id, "999999").status_code == 404
