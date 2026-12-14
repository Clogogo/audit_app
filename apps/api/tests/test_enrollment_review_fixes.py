"""Regression tests for the pre-merge review findings on the enrollment and
student-payment feature."""
from datetime import date

from main import app
from models import (
    AuditLog, BankStatement, BankTransaction, StudentPayment, Term, Transaction,
)
from utils.auth import get_current_user, hash_password

from tests.conftest import _make_role
from tests.test_charges_api import _charge, _enrol, _record, _roster
from tests.test_students_api import _make_term, _make_transaction


def _bank_credit(db, amount=2000, description="Transfer from parent", day=21):
    tx = Transaction(
        date=date(2026, 1, day), description=description, amount=amount,
        type="income", category="School Fees", bank="Opay",
    )
    db.add(tx)
    db.commit()
    db.refresh(tx)
    return tx


def _income(db):
    db.expire_all()
    return db.query(Transaction).filter(Transaction.type == "income").all()


def _auto_match(client):
    resp = client.post("/students/auto-match")
    assert resp.status_code == 200, resp.text
    return resp.json()


def _term_body(term, **changes):
    return {
        "name": term.name, "start_date": str(term.start_date), "end_date": str(term.end_date),
        "term_number": term.term_number, "academic_year": term.academic_year, **changes,
    }


# 1. deleting a term

def test_term_with_students_cannot_be_deleted(client, db_session):
    term = _make_term(db_session)
    _enrol(client, term)
    resp = client.delete(f"/terms/{term.id}")
    assert resp.status_code == 400
    assert db_session.get(Term, term.id) is not None


def test_term_with_only_payments_cannot_be_deleted(client, db_session):
    term = _make_term(db_session)
    _charge(client, term, class_code="N1")
    assert client.delete(f"/terms/{term.id}").status_code == 400


def test_empty_term_can_still_be_deleted(client, db_session):
    term = _make_term(db_session)
    assert client.delete(f"/terms/{term.id}").status_code == 204


# 2. money counted twice

def test_retried_save_records_money_once(client, db_session):
    term = _make_term(db_session)
    student, enrollment = _enrol(client, term)
    body = {"enrollment_id": enrollment["id"], "amount": 2000, "date": "2026-01-20", "payment_type": "school_fee"}
    url = f"/students/{student['id']}/payments/record"

    assert client.post(url, json=body, headers={"Idempotency-Key": "abc"}).status_code == 201
    assert client.post(url, json=body, headers={"Idempotency-Key": "abc"}).status_code == 409
    assert len(_income(db_session)) == 1


def test_auto_match_holds_a_bank_copy_of_hand_recorded_money(client, db_session):
    term = _make_term(db_session)
    student, enrollment = _enrol(client, term)
    assert _record(client, student, enrollment, 2000, payment_type="school_fee").status_code == 201
    copy = _bank_credit(db_session, description=f"TRF {enrollment['payment_reference']}")

    result = _auto_match(client)

    assert result["matched"] == 0 and result["held_for_review"] == 1
    assert [t["id"] for t in client.get("/duplicates/pending").json() if t["duplicate_of_id"]] == [copy.id]
    assert _roster(client, term)["Jane Doe"]["amount_paid"] == 2000
    # a second run must not link it while it waits for review
    assert _auto_match(client)["matched"] == 0


def test_bank_credit_marked_not_a_duplicate_is_then_matched(client, db_session):
    term = _make_term(db_session)
    student, enrollment = _enrol(client, term)
    _record(client, student, enrollment, 2000, payment_type="school_fee")
    copy = _bank_credit(db_session, description=f"TRF {enrollment['payment_reference']}")
    _auto_match(client)

    assert client.post(f"/duplicates/{copy.id}/mark-not-duplicate").status_code == 200

    assert _auto_match(client)["matched"] == 1
    assert _roster(client, term)["Jane Doe"]["amount_paid"] == 4000


def _resolve_twice_counted(client, db_session, keep_bank_copy):
    term = _make_term(db_session)
    student, enrollment = _enrol(client, term)
    _record(client, student, enrollment, 2000, payment_type="school_fee")
    manual_id = _income(db_session)[0].id
    copy = _bank_credit(db_session, description=f"TRF {enrollment['payment_reference']}")
    _auto_match(client)

    keep_id = copy.id if keep_bank_copy else manual_id
    assert client.post(f"/duplicates/{keep_id}/keep").status_code == 200

    assert [t.id for t in _income(db_session)] == [keep_id]
    assert _roster(client, term)["Jane Doe"]["amount_paid"] == 2000
    assert client.get("/duplicates/pending").json() == []
    return db_session.query(StudentPayment).one()


def test_keeping_the_bank_copy_moves_the_students_payment_to_it(client, db_session):
    assert _resolve_twice_counted(client, db_session, keep_bank_copy=True).match_method == "linked"


def test_keeping_the_hand_recorded_one_removes_the_bank_copy(client, db_session):
    assert _resolve_twice_counted(client, db_session, keep_bank_copy=False).match_method == "manual"


def test_statement_import_flags_a_copy_of_hand_recorded_money(client, db_session):
    term = _make_term(db_session)
    student, enrollment = _enrol(client, term)
    _record(client, student, enrollment, 2000, payment_type="school_fee")

    stmt = BankStatement(bank_name="Opay", file_type="csv", status="pending")
    db_session.add(stmt)
    db_session.flush()
    line = BankTransaction(
        statement_id=stmt.id, date=date(2026, 1, 21), description="Transfer from parent",
        amount=2000, transaction_type="credit",
    )
    db_session.add(line)
    db_session.commit()

    resp = client.post(f"/bank-statements/{stmt.id}/import-transactions", json={"items": [{
        "bank_transaction_id": line.id, "amount": 2000, "category": "School Fees",
        "description": "Transfer from parent", "date": "2026-01-21", "type": "income",
    }], "resolution_mode": "auto"})

    assert resp.status_code == 201, resp.text
    assert resp.json()["duplicates_flagged"] == 1
    assert len(_income(db_session)) == 2   # held for a person to decide, never auto-deleted


def test_cannot_record_money_the_bank_import_already_brought_in(client, db_session):
    term = _make_term(db_session)
    student, enrollment = _enrol(client, term)
    _bank_credit(db_session, description=f"TRF {enrollment['payment_reference']}")

    resp = _record(client, student, enrollment, 2000, payment_type="school_fee")

    assert resp.status_code == 400
    assert "Auto-Match" in resp.json()["detail"]
    assert len(_income(db_session)) == 1


# 3. audit trail

def _audit(db, entity_type):
    db.expire_all()
    rows = db.query(AuditLog).filter(AuditLog.entity_type == entity_type).order_by(AuditLog.id)
    return [r.action for r in rows]


def test_fee_changes_are_audit_logged(client, db_session):
    term = _make_term(db_session)
    charge = _charge(client, term, class_code="N1").json()
    client.patch(f"/charges/{charge['id']}", json={"name": "Excursion", "amount": 2500})
    client.delete(f"/charges/{charge['id']}")
    assert _audit(db_session, "charge") == ["create", "update", "delete"]


def test_fee_changes_made_from_a_class_are_audit_logged(client, db_session):
    term = _make_term(db_session)
    klass = next(c for c in client.get("/classes/").json() if c["code"] == "N1")
    base = {"name": klass["name"], "is_active": True, "term_id": term.id}
    client.patch(f"/classes/{klass['id']}", json={**base, "add_charges": [
        {"name": "Books", "amount": 500, "payment_type": "book_money"}]})
    charge_id = client.get("/charges/", params={"term_id": term.id}).json()[0]["id"]
    client.patch(f"/classes/{klass['id']}", json={**base, "remove_charge_ids": [charge_id]})
    assert _audit(db_session, "charge") == ["create", "delete"]


def test_linking_matching_and_unlinking_money_are_audit_logged(client, db_session):
    term = _make_term(db_session)
    student, enrollment = _enrol(client, term)
    tx = _make_transaction(db_session, amount=2000)
    linked = client.post(f"/students/{student['id']}/payments", json={
        "enrollment_id": enrollment["id"], "transaction_id": tx.id, "payment_type": "school_fee"}).json()
    client.delete(f"/students/payments/{linked['id']}")
    _bank_credit(db_session, description=f"TRF {enrollment['payment_reference']}")
    _auto_match(client)
    assert _audit(db_session, "student_payment") == ["create", "delete", "create"]


# 4. only income can be a student's payment

def test_an_expense_cannot_be_linked_as_a_payment(client, db_session):
    term = _make_term(db_session)
    student, enrollment = _enrol(client, term)
    tx = _make_transaction(db_session)
    tx.type = "expense"
    db_session.commit()
    body = {"enrollment_id": enrollment["id"], "transaction_id": tx.id, "payment_type": "school_fee"}

    assert client.post(f"/students/{student['id']}/payments", json=body).status_code == 400
    assert client.post(f"/students/{student['id']}/payments", json={**body, "transaction_id": 9999}).status_code == 400


def test_money_later_changed_to_an_expense_stops_counting(client, db_session):
    term = _make_term(db_session)
    student, enrollment = _enrol(client, term)
    _record(client, student, enrollment, 2000, payment_type="school_fee")
    _income(db_session)[0].type = "expense"
    db_session.commit()
    assert _roster(client, term)["Jane Doe"]["amount_paid"] == 0


# 5. long payment type names

def test_payment_type_column_fits_the_longest_key():
    assert StudentPayment.__table__.c.payment_type.type.length >= 30


# 6. totals agree

def test_overpaying_one_fee_pays_the_next_one_and_totals_agree(client, db_session):
    term = _make_term(db_session)
    student, enrollment = _enrol(client, term)
    trip = _charge(client, term, amount=2000, class_code="N1").json()
    _charge(client, term, amount=3000, payment_type="book_money", class_code="N1")
    _record(client, student, enrollment, 5000, charge_id=trip["id"])

    row = _roster(client, term)["Jane Doe"]

    assert sorted(c["paid"] for c in row["charges"]) == [2000, 3000]
    collected = sorted(c["collected"] for c in client.get("/charges/", params={"term_id": term.id}).json())
    assert collected == [2000, 3000]


def test_extra_money_moves_to_the_next_fee_of_the_same_type(client, db_session):
    term = _make_term(db_session)
    student, enrollment = _enrol(client, term)
    first = _charge(client, term, amount=2000, class_code="N1").json()
    _charge(client, term, amount=3000, class_code="N1")
    _record(client, student, enrollment, 5000, charge_id=first["id"])
    assert sorted(c["paid"] for c in _roster(client, term)["Jane Doe"]["charges"]) == [2000, 3000]


# 7. editing a term

def test_year_and_term_number_are_fixed_once_students_are_enrolled(client, db_session):
    term = _make_term(db_session)
    _enrol(client, term)
    for change in ({"academic_year": None}, {"academic_year": 2027}, {"term_number": 2}):
        resp = client.put(f"/terms/{term.id}", json=_term_body(term, **change))
        assert resp.status_code == 400, change
    assert client.put(f"/terms/{term.id}", json=_term_body(term, name="Renamed")).status_code == 200


def test_editing_a_term_keeps_fields_that_were_not_sent(client, db_session):
    term = _make_term(db_session)
    _enrol(client, term)
    resp = client.put(f"/terms/{term.id}", json={
        "name": "Renamed", "start_date": "2026-01-01", "end_date": "2026-04-01"})
    assert resp.status_code == 200, resp.text
    assert resp.json()["academic_year"] == 2026 and resp.json()["term_number"] == 1


def test_two_terms_cannot_share_a_year_and_number(client, db_session):
    term = _make_term(db_session)
    assert client.post("/terms/", json=_term_body(term, name="Copy")).status_code == 400
    assert client.put(f"/terms/{term.id}", json=_term_body(term, name="Same term")).status_code == 200


# 8. auto-match respects a person's decision

def test_auto_match_does_not_redo_an_undone_match(client, db_session):
    term = _make_term(db_session)
    _, enrollment = _enrol(client, term)
    _bank_credit(db_session, description=f"TRF {enrollment['payment_reference']}")
    _auto_match(client)
    receipt = _roster(client, term)["Jane Doe"]["receipts"][0]

    client.delete(f"/students/payments/{receipt['id']}")

    assert _auto_match(client)["matched"] == 0


def test_auto_match_skips_a_suspected_duplicate(client, db_session):
    term = _make_term(db_session)
    _, enrollment = _enrol(client, term)
    description = f"TRF {enrollment['payment_reference']}"
    original = _bank_credit(db_session, description=description)
    copy = _bank_credit(db_session, description=description)
    copy.is_potential_duplicate, copy.duplicate_of_id = True, original.id
    db_session.commit()

    assert _auto_match(client)["matched"] == 1
    assert db_session.query(StudentPayment).one().transaction_id == original.id


# 9. terms are readable with "transactions" access

def _as_user_with(client, *permissions):
    from models import User
    user = User(id=1, email="t@example.com", hashed_password=hash_password("x" * 12),
                full_name="T", is_active=True)
    user.role = _make_role("Custom", list(permissions))
    app.dependency_overrides[get_current_user] = lambda: user
    return client


def test_transactions_only_users_can_read_but_not_change_terms(client, db_session):
    term = _make_term(db_session)
    _as_user_with(client, "transactions")
    assert client.get("/terms/").status_code == 200
    assert client.post("/terms/", json=_term_body(term, term_number=2)).status_code == 403
    assert client.put(f"/terms/{term.id}", json=_term_body(term)).status_code == 403
    assert client.delete(f"/terms/{term.id}").status_code == 403


def test_users_with_neither_permission_cannot_read_terms(client):
    _as_user_with(client, "inventory")
    assert client.get("/terms/").status_code == 403


def test_an_undone_match_does_not_block_recording_money(client, db_session):
    term = _make_term(db_session)
    student, enrollment = _enrol(client, term)
    _bank_credit(db_session, description=f"TRF {enrollment['payment_reference']}")
    _auto_match(client)
    client.delete(f"/students/payments/{_roster(client, term)['Jane Doe']['receipts'][0]['id']}")

    assert _record(client, student, enrollment, 2000, payment_type="school_fee").status_code == 409
    assert _record(client, student, enrollment, 2000, payment_type="school_fee", is_new_money=True).status_code == 201


def test_a_later_bank_copy_still_shows_both_sides_for_review(client, db_session):
    term = _make_term(db_session)
    student, enrollment = _enrol(client, term)
    _record(client, student, enrollment, 2000, payment_type="school_fee")
    manual_id = _income(db_session)[0].id
    description = f"TRF {enrollment['payment_reference']}"
    first = _bank_credit(db_session, description=description)
    _auto_match(client)
    client.post(f"/duplicates/{first.id}/mark-not-duplicate")
    second = _bank_credit(db_session, description=description, day=22)

    _auto_match(client)

    assert {t["id"] for t in client.get("/duplicates/pending").json()} == {manual_id, second.id}
