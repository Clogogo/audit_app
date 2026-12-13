"""Regression tests for the second review of the enrollment and student-payment feature."""
from datetime import date

from models import BankAccount, BankStatement, BankTransaction, StudentPayment, Transaction

from tests.test_charges_api import _charge, _enrol, _record, _roster
from tests.test_enrollment_review_fixes import (
    _audit, _auto_match, _bank_credit, _income, _term_body,
)
from tests.test_students_api import _make_term


def _bank_line(db, matched_to, account_id=None):
    stmt = BankStatement(bank_name="Opay", file_type="csv", status="pending", bank_account_id=account_id)
    db.add(stmt)
    db.flush()
    line = BankTransaction(
        statement_id=stmt.id, date=date(2026, 1, 21), description="Transfer from parent",
        amount=2000, transaction_type="credit", matched_transaction_id=matched_to, match_status="matched",
    )
    db.add(line)
    db.commit()
    return line


def _recorded(client, db, name="Jane Doe", term=None):
    """A term, a student and 2000 typed in by hand for them."""
    term = term or _make_term(db)
    before = {t.id for t in _income(db)}
    student, enrollment = _enrol(client, term, name)
    assert _record(client, student, enrollment, 2000, payment_type="school_fee").status_code == 201
    tx_id = next(t.id for t in _income(db) if t.id not in before)
    return term, student, enrollment, tx_id


def _flagged_copy(db, original_id, **kwargs):
    copy = _bank_credit(db, **kwargs)
    copy.is_potential_duplicate, copy.duplicate_of_id = True, original_id
    db.get(Transaction, original_id).is_potential_duplicate = True
    db.commit()
    return copy.id


def _receipts(client, term, name="Jane Doe"):
    return _roster(client, term)[name]["receipts"]


# 1. money the bank confirms is never lost

def test_bank_money_kept_from_a_pair_survives_undo(client, db_session):
    account = BankAccount(bank_name="Opay")
    db_session.add(account)
    db_session.commit()
    term, _, enrollment, manual_id = _recorded(client, db_session)
    copy = _bank_credit(db_session, description=f"TRF {enrollment['payment_reference']}")
    copy.bank_account_id = account.id
    db_session.commit()
    _bank_line(db_session, copy.id, account.id)
    _auto_match(client)

    assert client.post(f"/duplicates/{manual_id}/keep").status_code == 200

    kept = _income(db_session)[0]
    assert (kept.id, kept.bank, kept.bank_account_id) == (copy.id, "Opay", account.id)
    assert manual_id != copy.id
    assert client.delete(f"/students/payments/{_receipts(client, term)[0]['id']}").status_code == 204
    assert [t.id for t in _income(db_session)] == [copy.id]
    assert db_session.query(BankTransaction).one().matched_transaction_id == copy.id
    assert db_session.query(StudentPayment).count() == 0


def test_undo_only_unlinks_a_hand_record_the_bank_has_matched(client, db_session):
    term, _, _, manual_id = _recorded(client, db_session)
    _bank_line(db_session, manual_id)

    client.delete(f"/students/payments/{_receipts(client, term)[0]['id']}")

    assert [t.id for t in _income(db_session)] == [manual_id]


# 2. term year and number

def test_mistyped_year_or_term_number_is_refused(client, db_session):
    term = _make_term(db_session)
    for change in ({"academic_year": 26}, {"academic_year": 20266}, {"term_number": 0}, {"term_number": 4}):
        body = _term_body(term, name="New", **{"term_number": 2, **change})
        assert client.post("/terms/", json=body).status_code == 422, change
        assert client.put(f"/terms/{term.id}", json=_term_body(term, **change)).status_code == 422, change


# 3. keep this one acts on what is on screen

def test_keep_original_deletes_the_copy_that_was_shown(client, db_session):
    original = _bank_credit(db_session)
    first = _flagged_copy(db_session, original.id)
    second = _flagged_copy(db_session, original.id)

    assert client.post(f"/duplicates/{original.id}/keep").status_code == 409
    assert len(_income(db_session)) == 3
    assert client.post(f"/duplicates/{original.id}/keep", params={"duplicate_id": second}).status_code == 200
    assert sorted(t.id for t in _income(db_session)) == [original.id, first]
    assert {t["id"] for t in client.get("/duplicates/pending").json()} == {original.id, first}


def test_keep_refuses_a_duplicate_id_that_is_not_the_pair(client, db_session):
    original = _bank_credit(db_session)
    other = _bank_credit(db_session, amount=999)
    resp = client.post(f"/duplicates/{original.id}/keep", params={"duplicate_id": other.id})
    assert resp.status_code == 400
    assert len(_income(db_session)) == 2


def test_keep_will_not_silently_drop_another_students_payment(client, db_session):
    term, _, _, jane_tx = _recorded(client, db_session)
    _, _, _, john_tx = _recorded(client, db_session, "John Roe", term)
    db_session.get(Transaction, john_tx).duplicate_of_id = jane_tx
    db_session.commit()

    resp = client.post(f"/duplicates/{john_tx}/keep")

    assert resp.status_code == 409
    assert "Jane Doe" in resp.json()["detail"] and "John Roe" in resp.json()["detail"]
    assert len(_income(db_session)) == 2
    assert db_session.query(StudentPayment).count() == 2


def test_pending_duplicates_name_the_student(client, db_session):
    _, _, _, manual_id = _recorded(client, db_session)
    copy = _bank_credit(db_session)
    client.post("/students/auto-match")
    copy_id = _flagged_copy(db_session, manual_id)

    names = {t["id"]: t["student_name"] for t in client.get("/duplicates/pending").json()}

    assert names[manual_id] == "Jane Doe" and names[copy_id] is None and copy.id not in names


# 4. a hand record the bank already confirmed is not a twin

def test_a_bank_confirmed_hand_record_is_not_flagged_against_new_money(client, db_session):
    _, _, enrollment, manual_id = _recorded(client, db_session)
    _bank_line(db_session, manual_id)
    _bank_credit(db_session, description=f"TRF {enrollment['payment_reference']}", day=22)

    result = _auto_match(client)

    assert result == {"matched": 1, "checked": 1, "held_for_review": 0}


# 5. audit trail

def test_recording_and_deleting_the_transaction_are_audit_logged(client, db_session):
    _, _, _, manual_id = _recorded(client, db_session)
    assert client.delete(f"/transactions/{manual_id}").status_code == 200
    assert _audit(db_session, "student_payment") == ["create", "delete"]


def test_moving_a_payment_to_the_bank_copy_is_audit_logged(client, db_session):
    _, _, enrollment, _ = _recorded(client, db_session)
    copy = _bank_credit(db_session, description=f"TRF {enrollment['payment_reference']}")
    _auto_match(client)
    client.post(f"/duplicates/{copy.id}/keep")
    assert _audit(db_session, "student_payment") == ["create", "update"]


# 6. the message points somewhere that exists

def test_already_banked_message_points_to_the_students_page(client, db_session):
    term = _make_term(db_session)
    student, enrollment = _enrol(client, term)
    _bank_credit(db_session, description=f"TRF {enrollment['payment_reference']}")
    resp = _record(client, student, enrollment, 2000, payment_type="school_fee")
    assert "Students page" in resp.json()["detail"]


# 7. custom fee types

def _excursion_type(client):
    resp = client.post("/payment-types/", json={"key": "excursion", "label": "Excursion"})
    assert resp.status_code == 201, resp.text


def test_bank_money_settles_a_custom_fee_when_no_school_fee_is_owed(client, db_session):
    term = _make_term(db_session)
    _excursion_type(client)
    _, enrollment = _enrol(client, term)
    _charge(client, term, amount=2000, payment_type="excursion", class_code="N1")
    _bank_credit(db_session, description=f"TRF {enrollment['payment_reference']}")

    _auto_match(client)

    assert [c["paid"] for c in _roster(client, term)["Jane Doe"]["charges"]] == [2000]


def test_a_custom_fee_named_in_the_narration_is_filed_under_it(client, db_session):
    term = _make_term(db_session)
    _excursion_type(client)
    _, enrollment = _enrol(client, term)
    _charge(client, term, amount=9000, payment_type="school_fee", class_code="N1")
    _charge(client, term, amount=2000, payment_type="excursion", class_code="N1")
    _bank_credit(db_session, description=f"EXCURSION {enrollment['payment_reference']}")

    _auto_match(client)

    paid = {c["payment_type"]: c["paid"] for c in _roster(client, term)["Jane Doe"]["charges"]}
    assert paid == {"school_fee": 0, "excursion": 2000}


def test_money_named_for_a_fee_nobody_owes_pays_what_is_owed(client, db_session):
    term = _make_term(db_session)
    _excursion_type(client)
    _, enrollment = _enrol(client, term)
    _charge(client, term, amount=2000, payment_type="excursion", class_code="N1")
    _bank_credit(db_session, description=f"party {enrollment['payment_reference']}")

    _auto_match(client)

    assert [c["paid"] for c in _roster(client, term)["Jane Doe"]["charges"]] == [2000]


def test_dismissing_one_copy_keeps_the_original_on_screen_for_the_other(client, db_session):
    original = _bank_credit(db_session)
    first = _flagged_copy(db_session, original.id)
    second = _flagged_copy(db_session, original.id)

    assert client.post(f"/duplicates/{first}/mark-not-duplicate").status_code == 200

    assert {t["id"] for t in client.get("/duplicates/pending").json()} == {original.id, second}
