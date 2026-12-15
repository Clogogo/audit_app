"""Regression tests for the fifth review."""
from datetime import date

import pytest

from models import AuditLog, BankStatement, BankTransaction, PaymentType, StudentPayment, Transaction

from tests.test_charges_api import _enrol, _record, _roster
from tests.test_enrollment_review_fixes import _auto_match, _bank_credit, _income
from tests.test_students_api import _make_term


def _fee(client, term, name, amount=2000, class_code="N1"):
    resp = client.post("/charges/", json={"name": name, "amount": amount, "term_id": term.id, "class_code": class_code})
    assert resp.status_code == 201, resp.text
    return resp.json()


def _type(db, key):
    return db.query(PaymentType).filter(PaymentType.key == key).one()


def _line(db, description, amount=2000, matched=None):
    stmt = BankStatement(bank_name="Opay", file_type="csv", status="pending")
    db.add(stmt)
    db.flush()
    line = BankTransaction(statement_id=stmt.id, date=date(2026, 1, 20), description=description,
                           amount=amount, transaction_type="credit",
                           matched_transaction_id=matched, match_status="matched" if matched else "unmatched")
    db.add(line)
    db.commit()
    return line


def _import(client, line, **extra):
    resp = client.post(f"/bank-statements/{line.statement_id}/import-transactions", json={"items": [{
        "bank_transaction_id": line.id, "type": "income", "amount": line.amount, "category": "School Fees",
        "description": line.description, "date": str(line.date)}], **extra})
    assert resp.status_code == 201, resp.text
    return resp.json()


def _ai_import(client, line):
    resp = client.post(f"/bank-statements-llm/{line.statement_id}/import", json={
        "statement_id": line.statement_id, "items": [{
            "transaction_index": 0, "type": "income", "amount": line.amount, "category": "School Fees",
            "description": line.description, "date": str(line.date)}]})
    assert resp.status_code in (200, 201), resp.text
    return resp.json()


# 1. unticking Active only hides the name; bank money is still read by it

def test_an_inactive_fee_name_is_still_read_from_the_narration(client, db_session):
    term = _make_term(db_session)
    _, enrollment = _enrol(client, term)
    _fee(client, term, "School Fee")
    _fee(client, term, "Uniform", 500)
    _type(db_session, "uniform").is_active = False
    db_session.commit()
    _bank_credit(db_session, amount=500, description=f"uniform {enrollment['payment_reference']}")

    _auto_match(client)

    assert {c["name"]: c["paid"] for c in _roster(client, term)["Jane Doe"]["charges"]} == {
        "School Fee": 0, "Uniform": 500}


# 2. an old term's reference still names the same student

def _two_terms(client, db):
    old = _make_term(db)
    new = _make_term(db, term_number=2, name="Second Term")
    student, first = _enrol(client, old)
    second = client.post(f"/students/{student['id']}/enrollments", json={"term_id": new.id, "class_code": "N1"}).json()
    return student, first, second


def test_bank_money_with_an_old_reference_is_held_against_the_hand_record(client, db_session):
    student, first, second = _two_terms(client, db_session)
    assert _record(client, student, second, 2000, payment_type="school_fee").status_code == 201
    _bank_credit(db_session, description=f"TRF {first['payment_reference']}")

    result = _auto_match(client)

    assert result["matched"] == 0
    assert db_session.query(StudentPayment).count() == 1


def test_recording_money_the_bank_shows_under_an_old_reference_is_refused(client, db_session):
    student, first, second = _two_terms(client, db_session)
    _bank_credit(db_session, description=f"TRF {first['payment_reference']}")

    resp = _record(client, student, second, 2000, is_new_money=True, payment_type="school_fee")

    assert resp.status_code == 400, resp.text
    assert len(_income(db_session)) == 1


# 3. a line already confirming a hand record is not imported again

@pytest.mark.parametrize("importer", [_import, _ai_import])
def test_an_overlapping_statement_does_not_create_the_money_again(client, db_session, importer):
    hand = Transaction(date=date(2026, 1, 19), description="Jane Doe - School Fee", amount=2000,
                       type="income", category="School Fees")
    db_session.add(hand)
    db_session.commit()
    _line(db_session, "TRF from parent", matched=hand.id)

    result = importer(client, _line(db_session, "TRF from parent"))

    assert result["saved"] == 0, result
    assert len(_income(db_session)) == 1


def test_two_payments_told_apart_by_reference_are_both_imported(client, db_session):
    paid = Transaction(date=date(2026, 1, 20), description="other", amount=2000, type="income", category="School Fees")
    db_session.add(paid)
    db_session.commit()
    first = _line(db_session, "TRF from parent", matched=paid.id)
    first.reference = "REF-1"
    second = _line(db_session, "TRF from parent")
    second.reference = "REF-2"
    db_session.commit()

    assert _import(client, second)["saved"] == 1


# 5. renaming a card does not take over a name's type

def test_a_renamed_card_does_not_take_over_the_name(client, db_session):
    term = _make_term(db_session)
    wrong = _fee(client, term, "Lesson Fee")
    client.patch(f"/charges/{wrong['id']}", json={"name": "School Fee", "amount": 2000})
    assert _fee(client, term, "School Fee", 3000)["payment_type"] == "school_fee"


def test_the_first_payment_of_a_name_decides_when_no_saved_name_matches(client, db_session):
    term = _make_term(db_session)
    _fee(client, term, "School Fee")
    _type(db_session, "school_fee").label = "Termly Fees"
    db_session.commit()
    wrong = _fee(client, term, "Lesson Fee")
    client.patch(f"/charges/{wrong['id']}", json={"name": "School Fee", "amount": 2000})
    assert _fee(client, term, "School Fee", 3000)["payment_type"] == "school_fee"


# 6. changes leave a record

def test_student_class_enrolment_and_name_changes_are_audited(client, db_session):
    term = _make_term(db_session)
    student, _ = _enrol(client, term)
    client.patch(f"/students/{student['id']}", json={"name": "Janet Doe"})
    klass = client.post("/classes/", json={"code": "X1", "name": "Extra"}).json()
    client.patch(f"/classes/{klass['id']}", json={"name": "Extra Two", "is_active": True})
    _fee(client, term, "Lab Fee")
    saved = _type(db_session, "lab_fee")
    client.patch(f"/payment-types/{saved.id}", json={"label": "Lab Fee", "is_active": False})

    logged = {(a.entity_type, a.action) for a in db_session.query(AuditLog)}
    assert {("student", "create"), ("student", "update"), ("enrollment", "create"),
            ("class", "create"), ("class", "update"),
            ("payment_type", "create"), ("payment_type", "update")} <= logged


# 7. only money recorded against a fee blocks deleting it

def test_a_fee_paid_only_by_auto_matched_money_can_be_deleted(client, db_session):
    term = _make_term(db_session)
    _, enrollment = _enrol(client, term)
    fee = _fee(client, term, "School Fee")
    _bank_credit(db_session, description=f"TRF {enrollment['payment_reference']}")
    _auto_match(client)

    assert client.delete(f"/charges/{fee['id']}").status_code == 204
    assert _roster(client, term)["Jane Doe"]["amount_paid"] == 2000  # the money stays with the student


# 8. say where to go when the bank copy is waiting on Duplicates

def test_a_suspected_copy_points_to_the_duplicates_page(client, db_session):
    term = _make_term(db_session)
    student, enrollment = _enrol(client, term)
    other = _bank_credit(db_session, description="TRF")
    copy = _bank_credit(db_session, description=f"TRF {enrollment['payment_reference']}")
    copy.duplicate_of_id = other.id
    db_session.commit()

    resp = _record(client, student, enrollment, 2000, is_new_money=True, payment_type="school_fee")

    assert "Duplicates page" in resp.json()["detail"], resp.text


# 9. automatic clean-up moves the bank line to the record that stays

def test_auto_resolving_a_duplicate_moves_the_bank_line(client, db_session, monkeypatch):
    kept = Transaction(date=date(2026, 1, 2), description="earlier", amount=2000, type="income", category="School Fees")
    db_session.add(kept)
    db_session.commit()
    monkeypatch.setattr("routers.bank_statements.detect_duplicates_for_transaction",
                        lambda db, tx: [(db.get(Transaction, kept.id), 0.9)])
    line = _line(db_session, "TRF from parent")

    _import(client, line, resolution_mode="auto")

    db_session.expire_all()
    assert db_session.get(BankTransaction, line.id).matched_transaction_id == kept.id
