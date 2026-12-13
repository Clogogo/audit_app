"""Regression tests for the third review of the enrollment and student-payment feature."""
import json
from datetime import date

import pytest

from models import AuditLog, BankAccount, BankStatement, BankTransaction, StudentPayment, Transaction

from tests.test_charges_api import _charge, _enrol, _record, _roster
from tests.test_enrollment_review_fixes import _auto_match, _bank_credit, _income
from tests.test_students_api import _make_term


@pytest.fixture
def account(db_session):
    account = BankAccount(bank_name="Opay")
    db_session.add(account)
    db_session.commit()
    return account


def _statement(db, account, *lines):
    stmt = BankStatement(bank_name="Opay", file_type="csv", status="pending", bank_account_id=account.id)
    db.add(stmt)
    db.flush()
    rows = [BankTransaction(
        statement_id=stmt.id, date=date(2026, 1, 21), description=description,
        amount=2000, transaction_type="credit",
    ) for description in lines]
    db.add_all(rows)
    db.commit()
    return stmt, rows


def _import(client, stmt, line, description="Transfer from parent"):
    resp = client.post(f"/bank-statements/{stmt.id}/import-transactions", json={"items": [{
        "bank_transaction_id": line.id, "amount": 2000, "category": "School Fees",
        "description": description, "date": "2026-01-21", "type": "income",
    }]})
    assert resp.status_code == 201, resp.text
    return resp.json()


def _manual_match(client, line, tx_id):
    resp = client.post("/reconcile/manual-match", json={"bank_transaction_id": line.id, "transaction_id": tx_id})
    assert resp.status_code == 200, resp.text


def _account_of(db, tx_id):
    db.expire_all()
    return db.get(Transaction, tx_id).bank_account_id


def _hand(client, db, name="Jane Doe", term=None):
    term = term or _make_term(db)
    before = {t.id for t in _income(db)}
    student, enrollment = _enrol(client, term, name)
    assert _record(client, student, enrollment, 2000, payment_type="school_fee").status_code == 201
    return term, student, enrollment, next(t.id for t in _income(db) if t.id not in before)


# 1 + 6. the bank's record is the one that stays

def test_keeping_the_hand_record_keeps_the_bank_record_instead(client, db_session, account):
    term, _, _, manual_id = _hand(client, db_session)
    stmt, [line] = _statement(db_session, account, "Transfer from parent")
    assert _import(client, stmt, line)["duplicates_flagged"] == 1
    bank_id = next(t.id for t in _income(db_session) if t.id != manual_id)

    resp = client.post(f"/duplicates/{manual_id}/keep", params={"duplicate_id": bank_id})

    assert resp.json()["kept_id"] == bank_id
    assert [t.id for t in _income(db_session)] == [bank_id]
    assert db_session.query(StudentPayment).one().transaction_id == bank_id
    assert _roster(client, term)["Jane Doe"]["amount_paid"] == 2000
    # the same line arriving again in an overlapping statement is recognised
    again, [line2] = _statement(db_session, account, "Transfer from parent")
    assert _import(client, again, line2)["reconciled"] == 1
    assert len(_income(db_session)) == 1


def test_other_flagged_copies_stay_in_the_queue_when_their_partner_is_removed(client, db_session):
    original = _bank_credit(db_session)
    copies = [_bank_credit(db_session), _bank_credit(db_session)]
    for copy in copies:
        copy.is_potential_duplicate, copy.duplicate_of_id = True, original.id
    db_session.commit()
    first, second = (c.id for c in copies)

    client.post(f"/duplicates/{first}/keep")

    assert {t["id"] for t in client.get("/duplicates/pending").json()} == {first, second}


def test_moving_bank_lines_is_audit_logged(client, db_session, account):
    _, [one, two] = _statement(db_session, account, "a", "b")
    first, second = _bank_credit(db_session), _bank_credit(db_session)
    _manual_match(client, one, first.id)
    _manual_match(client, two, second.id)
    second.duplicate_of_id, gone_id = first.id, second.id
    db_session.commit()

    client.post(f"/duplicates/{first.id}/keep")

    moved = db_session.query(AuditLog).filter(AuditLog.entity_type == "reconciliation", AuditLog.action == "moved").one()
    assert moved.entity_id == two.id and json.loads(moved.old_values)["matched_transaction_id"] == gone_id


# 2. auto-match never crosses students

def test_reconciliation_auto_match_skips_another_students_record(client, db_session, account):
    term, _, _, ada_tx = _hand(client, db_session, "Ada")
    _, bola = _enrol(client, term, "Bola")
    stmt, [line] = _statement(db_session, account, f"Ada school fee {bola['payment_reference']}")
    db_session.get(Transaction, ada_tx).description = line.description
    db_session.commit()

    assert client.post(f"/reconcile/{stmt.id}/auto-match").status_code == 200

    db_session.expire_all()
    assert db_session.get(BankTransaction, line.id).matched_transaction_id is None


# 3. record money checks the bank first

def test_record_money_offers_matching_bank_payments_first(client, db_session):
    term = _make_term(db_session)
    student, enrollment = _enrol(client, term)
    charge = _charge(client, term, class_code="N1").json()
    bank = _bank_credit(db_session, description="Transfer from parent")

    resp = _record(client, student, enrollment, 2000, charge_id=charge["id"])

    assert resp.status_code == 409
    assert [p["id"] for p in resp.json()["detail"]["bank_payments"]] == [bank.id]
    assert len(_income(db_session)) == 1
    # "use this one" counts the bank payment toward the fee
    linked = client.post(f"/students/{student['id']}/payments", json={
        "enrollment_id": enrollment["id"], "transaction_id": bank.id, "charge_id": charge["id"]})
    assert linked.status_code == 201, linked.text
    assert [c["paid"] for c in _roster(client, term)["Jane Doe"]["charges"]] == [2000]


def test_record_money_can_be_confirmed_as_new(client, db_session):
    term = _make_term(db_session)
    student, enrollment = _enrol(client, term)
    _bank_credit(db_session)

    resp = client.post(f"/students/{student['id']}/payments/record", headers={"Idempotency-Key": "k1"}, json={
        "enrollment_id": enrollment["id"], "amount": 2000, "date": "2026-01-20",
        "payment_type": "school_fee", "is_new_money": True})

    assert resp.status_code == 201, resp.text
    assert len(_income(db_session)) == 2


def test_bank_payments_that_cannot_be_this_students_are_not_offered(client, db_session):
    term = _make_term(db_session)
    student, enrollment = _enrol(client, term)
    _, other = _enrol(client, term, "Bola")
    _bank_credit(db_session, amount=999)
    _bank_credit(db_session, description=f"TRF {other['payment_reference']}")

    assert _record(client, student, enrollment, 2000, payment_type="school_fee").status_code == 201


# 4. deleting a statement undoes what matching added

@pytest.mark.parametrize("delete", [
    lambda c, i: c.delete(f"/bank-statements/{i}"),
    lambda c, i: c.post("/bank-statements/batch-delete", json={"ids": [i]}),
    lambda c, i: c.delete(f"/bank-statements-llm/{i}"),
])
def test_deleting_a_statement_releases_the_account(client, db_session, account, delete):
    tx = _bank_credit(db_session)
    tx.bank = None
    db_session.commit()
    stmt, [one, two] = _statement(db_session, account, "a", "b")
    _manual_match(client, one, tx.id)
    _manual_match(client, two, tx.id)
    assert _account_of(db_session, tx.id) == account.id

    assert delete(client, stmt.id).status_code in (200, 204)

    assert _account_of(db_session, tx.id) is None


# 5. a line that already has a record in the account is not counted again

@pytest.mark.parametrize("unmatch_first", [False, True])
def test_rematching_an_imported_line_to_a_hand_record_does_not_double_the_account(
    client, db_session, account, unmatch_first,
):
    stmt, [line] = _statement(db_session, account, "Transfer from parent")
    _import(client, stmt, line)
    hand = Transaction(date=date(2026, 1, 21), description="typed", amount=2000, type="income", category="School Fees")
    db_session.add(hand)
    db_session.commit()
    if unmatch_first:
        client.delete(f"/reconcile/match/{line.id}")

    _manual_match(client, line, hand.id)

    assert _account_of(db_session, hand.id) is None


def test_ai_import_skips_a_line_that_is_already_matched(client, db_session, account):
    stmt, [line] = _statement(db_session, account, "Transfer from parent")
    tx = _bank_credit(db_session, description="something else entirely")
    _manual_match(client, line, tx.id)

    resp = client.post(f"/bank-statements-llm/{stmt.id}/import", json={"statement_id": stmt.id, "items": [{
        "transaction_index": 0, "amount": 2000, "category": "School Fees",
        "description": "Transfer from parent", "date": "2026-01-21", "type": "income"}]})

    assert resp.json()["saved"] == 0, resp.text
    assert len(_income(db_session)) == 1


# 7. class codes must be readable inside a payment reference

def test_class_codes_must_fit_the_payment_reference(client, db_session):
    for code in ("p7", "GRADE", "A-1", ""):
        assert client.post("/classes/", json={"code": code, "name": f"x{code}"}).status_code == 422, code
    assert client.post("/classes/", json={"code": "P7", "name": "Primary Seven"}).status_code == 201
