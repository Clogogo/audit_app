"""Regression tests for the sixth review: statement imports must not lose money."""
from datetime import date

import pytest

from models import BankAccount, BankStatement, BankTransaction, Transaction

from tests.test_enrollment_review_fixes import _income


def _statement(db, rows=1, account=None, matched=None):
    """A statement of identical 2000 credits; the first is matched to `matched`."""
    stmt = BankStatement(bank_name="Opay", file_type="csv", status="pending",
                         bank_account_id=account.id if account else None)
    db.add(stmt)
    db.flush()
    lines = [BankTransaction(statement_id=stmt.id, date=date(2026, 1, 20), description="TRF from parent",
                             amount=2000, transaction_type="credit") for _ in range(rows)]
    if matched:
        lines[0].matched_transaction_id, lines[0].match_status = matched.id, "matched"
    db.add_all(lines)
    db.commit()
    return lines


def _money(db, **extra):
    tx = Transaction(date=date(2026, 1, 20), description="TRF from parent", amount=2000,
                     type="income", category="School Fees", bank="Opay", **extra)
    db.add(tx)
    db.commit()
    return tx


def _account(db):
    account = BankAccount(bank_name="Opay")
    db.add(account)
    db.commit()
    return account


def _item(line):
    return {"type": "income", "amount": line.amount, "category": "School Fees",
            "description": line.description, "date": str(line.date)}


def _import(client, lines, **extra):
    resp = client.post(f"/bank-statements/{lines[0].statement_id}/import-transactions", json={
        "items": [{"bank_transaction_id": line.id, **_item(line)} for line in lines], **extra})
    assert resp.status_code == 201, resp.text
    return resp.json()


def _ai_import(client, lines, start=0):
    stmt_id = lines[0].statement_id
    resp = client.post(f"/bank-statements-llm/{stmt_id}/import", json={
        "statement_id": stmt_id,
        "items": [{"transaction_index": start + i, **_item(line)} for i, line in enumerate(lines)]})
    assert resp.status_code in (200, 201), resp.text
    return resp.json()


# 1. a record this statement already holds can't absorb a second line

@pytest.mark.parametrize("ai", [False, True])
def test_a_second_payment_on_the_same_statement_is_still_imported(client, db_session, ai):
    record = _money(db_session)
    _statement(db_session, matched=record)                      # the earlier statement
    lines = _statement(db_session, rows=2, matched=record)      # overlaps it, plus one more

    result = _ai_import(client, lines[1:], start=1) if ai else _import(client, lines[1:])

    assert result["saved"] == 1, result
    assert len(_income(db_session)) == 2


# 2. another account's payment is other money

@pytest.mark.parametrize("ai", [False, True])
def test_the_same_line_in_another_account_is_imported(client, db_session, ai):
    first, second = _account(db_session), _account(db_session)
    record = _money(db_session, bank_account_id=first.id)
    record.description = "typed by hand"
    db_session.commit()
    _statement(db_session, account=first, matched=record)
    lines = _statement(db_session, account=second)

    result = _ai_import(client, lines) if ai else _import(client, lines)

    assert result["saved"] == 1, result


# 3. the record that stays gets the account

def test_auto_clean_up_gives_the_kept_record_the_account(client, db_session, monkeypatch):
    account = _account(db_session)
    kept = _money(db_session)
    kept.date = date(2026, 1, 2)
    db_session.commit()
    monkeypatch.setattr("routers.bank_statements.detect_duplicates_for_transaction",
                        lambda db, tx: [(db.get(Transaction, kept.id), 0.9)])

    _import(client, _statement(db_session, account=account), resolution_mode="auto")

    db_session.expire_all()
    assert db_session.get(Transaction, kept.id).bank_account_id == account.id


# 4. rows of one statement are never each other's duplicates

def test_auto_clean_up_keeps_two_identical_rows_of_one_statement(client, db_session):
    lines = _statement(db_session, rows=2)

    result = _import(client, lines, resolution_mode="auto")

    assert result["saved"] == 2, result
    assert len(_income(db_session)) == 2
    db_session.expire_all()
    matched = {db_session.get(BankTransaction, line.id).matched_transaction_id for line in lines}
    assert matched == {t.id for t in _income(db_session)}
