"""Splits and duplicates must not silently drop what points at a transaction."""
from datetime import date

from models import (
    AuditLog, BankAccount, BankStatement, BankTransaction, PayrollEntry, SchoolLoan, Staff,
    Transaction,
)
from utils.bank_match import adopt_bank_account, release_bank_account

LINES = {"lines": [
    {"amount": 60.0, "category": "Books", "description": "first"},
    {"amount": 40.0, "category": "Uniforms", "description": "second"},
]}


def _tx(db, **values) -> Transaction:
    tx = Transaction(**{"type": "income", "amount": 100.0, "category": "Other", "description": "d",
                        "date": date(2026, 2, 1), "currency": "NGN", **values})
    db.add(tx)
    db.commit()
    return tx


def _loan(db, tx: Transaction) -> SchoolLoan:
    loan = SchoolLoan(lender_name="Lender", loan_amount=100.0, collected_date=date(2026, 2, 1),
                      transaction_id=tx.id)
    db.add(loan)
    db.commit()
    return loan


def test_unmatching_takes_the_account_back_from_lines_split_afterwards(client, db_session):
    account = BankAccount(bank_name="GTB")
    db_session.add(account)
    db_session.flush()
    statement = BankStatement(file_type="csv", bank_name="GTB", bank_account_id=account.id)
    db_session.add(statement)
    db_session.flush()
    tx = _tx(db_session)
    line = BankTransaction(statement_id=statement.id, date=tx.date, description="in", amount=100.0,
                           transaction_type="credit")
    db_session.add(line)
    db_session.flush()
    adopt_bank_account(db_session, tx, line, account.id)
    line.matched_transaction_id = tx.id
    db_session.commit()
    assert client.put(f"/transactions/{tx.id}/splits", json=LINES).status_code == 200

    release_bank_account(db_session, line)
    db_session.commit()

    children = db_session.query(Transaction).filter(Transaction.split_parent_id == tx.id).all()
    assert [child.bank_account_id for child in children] == [None, None]


def test_splitting_a_transaction_that_records_a_loan_is_refused(client, db_session):
    tx = _tx(db_session)
    _loan(db_session, tx)

    response = client.put(f"/transactions/{tx.id}/splits", json=LINES)

    assert response.status_code == 409, response.text


def test_changing_a_split_whose_line_records_a_loan_is_refused(client, db_session):
    tx = _tx(db_session)
    lines = client.put(f"/transactions/{tx.id}/splits", json=LINES).json()["split_lines"]
    loan = _loan(db_session, db_session.get(Transaction, lines[0]["id"]))

    assert client.put(f"/transactions/{tx.id}/splits", json=LINES).status_code == 409
    assert client.delete(f"/transactions/{tx.id}/splits").status_code == 409
    db_session.refresh(loan)
    assert loan.transaction_id == lines[0]["id"]


def test_resolving_a_duplicate_does_not_destroy_a_split(client, db_session):
    kept = _tx(db_session)
    split = _tx(db_session, description="copy")
    assert client.put(f"/transactions/{split.id}/splits", json=LINES).status_code == 200
    split.duplicate_of_id, split.is_potential_duplicate = kept.id, True
    db_session.commit()

    response = client.post(f"/duplicates/{kept.id}/keep", params={"duplicate_id": split.id})

    assert response.status_code == 409, response.text
    assert db_session.query(Transaction).filter(Transaction.split_parent_id == split.id).count() == 2


def test_resolving_a_duplicate_moves_its_payroll_link(client, db_session):
    staff = Staff(full_name="Ada Obi", monthly_gross=100.0, is_active=True)
    db_session.add(staff)
    db_session.commit()
    kept = _tx(db_session, type="expense")
    gone = _tx(db_session, type="expense", description="copy")
    entry = PayrollEntry(staff_id=staff.id, period_year=2026, period_month=2, gross_salary=100.0,
                         net_salary=100.0, is_paid=True, transaction_id=gone.id)
    db_session.add(entry)
    gone.duplicate_of_id, gone.is_potential_duplicate = kept.id, True
    db_session.commit()

    response = client.post(f"/duplicates/{kept.id}/keep", params={"duplicate_id": gone.id})

    assert response.status_code == 200, response.text
    db_session.refresh(entry)
    assert entry.transaction_id == kept.id


def test_resolving_a_duplicate_moves_its_loan_link(client, db_session):
    kept = _tx(db_session)
    gone = _tx(db_session, description="copy")
    loan = _loan(db_session, gone)
    gone.duplicate_of_id, gone.is_potential_duplicate = kept.id, True
    db_session.commit()

    response = client.post(f"/duplicates/{kept.id}/keep", params={"duplicate_id": gone.id})

    assert response.status_code == 200, response.text
    db_session.refresh(loan)
    assert loan.transaction_id == kept.id


def test_resolving_duplicates_that_each_record_a_loan_is_refused(client, db_session):
    kept = _tx(db_session)
    gone = _tx(db_session, description="copy")
    loans = [_loan(db_session, kept), _loan(db_session, gone)]
    gone.duplicate_of_id, gone.is_potential_duplicate = kept.id, True
    db_session.commit()

    response = client.post(f"/duplicates/{kept.id}/keep", params={"duplicate_id": gone.id})

    assert response.status_code == 409, response.text
    db_session.refresh(loans[1])
    assert loans[1].transaction_id == gone.id
