"""A bank line matched to an existing record gives that record its bank account,
so the money counts in the account's balance."""
from datetime import date

import pytest

from models import BankAccount, BankStatement, BankTransaction, Transaction


@pytest.fixture
def account(db_session):
    account = BankAccount(bank_name="Opay")
    db_session.add(account)
    db_session.commit()
    return account


def _tx(db, type="income", **extra):
    tx = Transaction(date=date(2026, 1, 20), description="Transfer from parent", amount=2000,
                     type=type, category="School Fees", **extra)
    db.add(tx)
    db.commit()
    return tx


def _line(db, account, transaction_type="credit", amount=2000):
    stmt = BankStatement(bank_name="Opay", file_type="csv", status="pending",
                         bank_account_id=account.id if account else None)
    db.add(stmt)
    db.flush()
    line = BankTransaction(statement_id=stmt.id, date=date(2026, 1, 20), description="Transfer from parent",
                           amount=amount, transaction_type=transaction_type)
    db.add(line)
    db.commit()
    return line


def _where(db, tx):
    db.expire_all()
    tx = db.get(Transaction, tx.id)
    return tx.bank, tx.bank_account_id


def _manual_match(client, line, tx):
    resp = client.post("/reconcile/manual-match", json={"bank_transaction_id": line.id, "transaction_id": tx.id})
    assert resp.status_code == 200, resp.text


def _balance_income(client, account):
    return client.get(f"/bank-statements/bank-accounts/{account.id}").json()["total_income"]


def test_manual_match_counts_the_record_in_the_account_and_unmatch_takes_it_out(client, db_session, account):
    tx, line = _tx(db_session), _line(db_session, account)

    _manual_match(client, line, tx)
    assert _where(db_session, tx) == ("Opay", account.id)
    assert _balance_income(client, account) == 2000

    assert client.delete(f"/reconcile/match/{line.id}").status_code == 200
    assert _where(db_session, tx) == (None, None)
    assert _balance_income(client, account) == 0


def test_moving_a_line_to_another_record_releases_the_first(client, db_session, account):
    first, second, line = _tx(db_session), _tx(db_session), _line(db_session, account)
    _manual_match(client, line, first)

    _manual_match(client, line, second)

    assert _where(db_session, first) == (None, None)
    assert _where(db_session, second) == ("Opay", account.id)


def test_unmatching_one_of_two_lines_keeps_the_account(client, db_session, account):
    tx, one, two = _tx(db_session), _line(db_session, account), _line(db_session, account)
    _manual_match(client, one, tx)
    _manual_match(client, two, tx)

    client.delete(f"/reconcile/match/{one.id}")
    assert _where(db_session, tx) == ("Opay", account.id)
    client.delete(f"/reconcile/match/{two.id}")
    assert _where(db_session, tx) == (None, None)


def test_auto_match_gives_the_record_the_statements_account(client, db_session, account):
    tx, line = _tx(db_session), _line(db_session, account)
    assert client.post(f"/reconcile/{line.statement_id}/auto-match").status_code == 200
    assert _where(db_session, tx) == ("Opay", account.id)


def test_statement_import_gives_a_reconciled_record_the_account(client, db_session, account):
    tx, line = _tx(db_session), _line(db_session, account)
    resp = client.post(f"/bank-statements/{line.statement_id}/import-transactions", json={"items": [{
        "bank_transaction_id": line.id, "amount": 2000, "category": "School Fees",
        "description": "Transfer from parent", "date": "2026-01-20", "type": "income",
    }]})
    assert resp.json()["reconciled"] == 1, resp.text
    assert _where(db_session, tx) == ("Opay", account.id)


@pytest.mark.parametrize("tx_type, direction, amount", [
    ("transfer", "credit", 2000),  # balance works out transfer direction from the lines
    ("income", "debit", 2000),     # the line says money left, the record says it came in
    ("income", "credit", 2500),    # a discrepancy is not confirmation
])
def test_records_the_line_does_not_confirm_are_left_alone(client, db_session, account, tx_type, direction, amount):
    tx, line = _tx(db_session, type=tx_type), _line(db_session, account, direction, amount)
    _manual_match(client, line, tx)
    assert _where(db_session, tx) == (None, None)


def test_a_record_that_already_has_an_account_keeps_it(client, db_session, account):
    other = BankAccount(bank_name="Moniepoint")
    db_session.add(other)
    db_session.commit()
    tx = _tx(db_session, bank="Moniepoint", bank_account_id=other.id)
    line = _line(db_session, account)

    _manual_match(client, line, tx)
    client.delete(f"/reconcile/match/{line.id}")

    assert _where(db_session, tx) == ("Moniepoint", other.id)


def test_ai_statement_import_gives_a_reconciled_record_the_account(client, db_session, account):
    tx, line = _tx(db_session), _line(db_session, account)
    resp = client.post(f"/bank-statements-llm/{line.statement_id}/import", json={
        "statement_id": line.statement_id, "items": [{
            "transaction_index": 0, "amount": 2000, "category": "School Fees",
            "description": "Transfer from parent", "date": "2026-01-20", "type": "income",
        }]})
    assert resp.json()["reconciled"] == 1, resp.text
    assert _where(db_session, tx) == ("Opay", account.id)
