"""A bank line matched to a record that has no bank account gives it the
statement's one, so the money counts in that account's balance."""
import json
from typing import Optional

from sqlalchemy import func
from sqlalchemy.orm import Session

from models import AuditLog, BankAccount, BankStatement, BankTransaction, Transaction
from utils.audit import AuditLogger

_ADOPTED = "account_from_statement"
# transfers are left out: the balance reads their direction from the lines themselves
_DIRECTION = {"income": "credit", "expense": "debit"}


def adopt_bank_account(db: Session, tx: Transaction, line: BankTransaction, account_id: int | None) -> None:
    """Call when `line` is matched to `tx`. Does not commit."""
    if (
        tx.bank_account_id or not account_id
        or _DIRECTION.get(tx.type) != line.transaction_type
        or abs(tx.amount - line.amount) > 0.01
    ):
        return
    account = db.get(BankAccount, account_id)
    if not account or _line_has_its_own_record(db, tx, line, account_id):
        return
    old = {"bank": tx.bank, "bank_account_id": None}
    tx.bank, tx.bank_account_id = tx.bank or account.bank_name, account.id
    AuditLogger.log_update(db, "transaction", tx.id, old, {"bank": tx.bank, "bank_account_id": account.id})
    # kept separately so that unmatching knows what to put back
    AuditLogger.log_action(db, "transaction", tx.id, _ADOPTED, old, {"bank_account_id": account.id})
    for child in tx.split_lines:
        child_old = {"bank": child.bank, "bank_account_id": child.bank_account_id}
        child.bank, child.bank_account_id = tx.bank, account.id
        AuditLogger.log_update(db, "transaction", child.id, child_old,
                               {"bank": child.bank, "bank_account_id": child.bank_account_id})
        AuditLogger.log_action(db, "transaction", child.id, _ADOPTED, child_old,
                               {"bank_account_id": child.bank_account_id})


def _line_has_its_own_record(db: Session, tx: Transaction, line: BankTransaction, account_id: int) -> bool:
    """True when the account already holds a record standing for this line (it
    was imported, then the line was matched elsewhere): a second would double it."""
    db.flush()  # the callers' pending matches and releases must be visible
    other_lines = db.query(BankTransaction.matched_transaction_id).filter(
        BankTransaction.matched_transaction_id.isnot(None), BankTransaction.id != line.id,
    )
    return db.query(Transaction.id).filter(
        Transaction.id != tx.id, Transaction.split_parent_id.is_(None), Transaction.id.notin_(other_lines),
        Transaction.bank_account_id == account_id, Transaction.type == tx.type, Transaction.date == line.date,
        Transaction.amount.between(line.amount - 0.01, line.amount + 0.01),
    ).first() is not None


def _adoption(db: Session, tx: Transaction) -> AuditLog | None:
    """The entry saying matching gave `tx` the account it has now, if it did."""
    entry = db.query(AuditLog).filter(
        AuditLog.entity_type == "transaction", AuditLog.entity_id == tx.id, AuditLog.action == _ADOPTED,
    ).order_by(AuditLog.id.desc()).first()
    if entry and json.loads(entry.new_values)["bank_account_id"] == tx.bank_account_id:
        return entry
    return None


def hand_over_account(db: Session, gone: Transaction, kept: Transaction) -> None:
    """A duplicate is being removed: `kept` takes its bank and account if it
    has none, including how it came by them. Does not commit."""
    old = {"bank": kept.bank, "bank_account_id": kept.bank_account_id}
    adopted = _adoption(db, gone)
    took_account = not kept.bank_account_id and bool(gone.bank_account_id)
    kept.bank = kept.bank or gone.bank
    kept.bank_account_id = kept.bank_account_id or gone.bank_account_id
    new = {"bank": kept.bank, "bank_account_id": kept.bank_account_id}
    if new == old:
        return
    AuditLogger.log_update(db, "transaction", kept.id, old, new)
    for child in kept.split_lines:
        child.bank, child.bank_account_id = kept.bank, kept.bank_account_id
    if took_account and adopted:
        AuditLogger.log_action(db, "transaction", kept.id, _ADOPTED, old, {"bank_account_id": kept.bank_account_id})


def release_statement(db: Session, statement_id: int) -> None:
    """Call before deleting a statement: undoes what matching its lines added."""
    lines = db.query(BankTransaction).filter(
        BankTransaction.statement_id == statement_id, BankTransaction.matched_transaction_id.isnot(None),
    ).all()
    for line in lines:
        release_bank_account(db, line)
        line.matched_transaction_id = None
        db.flush()  # so the next line sees this one as gone


def release_bank_account(db: Session, line: BankTransaction) -> None:
    """Call before `line` stops pointing at its record. Takes back an account
    that matching added, once no other line is matched to it. Does not commit."""
    tx = db.get(Transaction, line.matched_transaction_id) if line.matched_transaction_id else None
    if not tx or db.query(BankTransaction.id).filter(
        BankTransaction.matched_transaction_id == tx.id, BankTransaction.id != line.id,
    ).first():
        return
    entry = _adoption(db, tx)
    if not entry:
        return
    old = {"bank": tx.bank, "bank_account_id": tx.bank_account_id}
    tx.bank, tx.bank_account_id = json.loads(entry.old_values)["bank"], None
    AuditLogger.log_update(db, "transaction", tx.id, old, {"bank": tx.bank, "bank_account_id": None})
    # split lines always sit where their parent does, whether made before or after the match
    for child in tx.split_lines:
        child_old = {"bank": child.bank, "bank_account_id": child.bank_account_id}
        child.bank, child.bank_account_id = tx.bank, None
        AuditLogger.log_update(db, "transaction", child.id, child_old,
                               {"bank": child.bank, "bank_account_id": None})


def held_by_statement(db: Session, statement_id: int) -> set[int]:
    """Records this statement's lines already confirm: no other line of it can."""
    return {r[0] for r in db.query(BankTransaction.matched_transaction_id).filter(
        BankTransaction.statement_id == statement_id, BankTransaction.matched_transaction_id.isnot(None),
    )}


def confirmed_earlier(
    db: Session, line: BankTransaction, bank_name: str, taken: set[int], account_id: Optional[int],
) -> Optional[Transaction]:
    """The record an earlier statement's copy of this line already confirms.
    Its own description or date may differ, e.g. money typed in by hand."""
    words = (line.description or "").strip().lower()[:40]
    if not words:
        return None
    earlier = (
        db.query(BankTransaction, BankStatement.bank_account_id)
        .join(BankStatement, BankStatement.id == BankTransaction.statement_id)
        .filter(
            BankTransaction.statement_id != line.statement_id,
            BankTransaction.matched_transaction_id.isnot(None),
            func.lower(BankStatement.bank_name) == bank_name.lower(),
            BankTransaction.date == line.date,
            BankTransaction.transaction_type == line.transaction_type,
            func.abs(BankTransaction.amount - line.amount) <= 0.01,
        )
        .order_by(BankTransaction.id)
    )
    for other, other_account in earlier:
        if other.matched_transaction_id in taken or (other.description or "").strip().lower()[:40] != words:
            continue
        if line.reference and other.reference and line.reference != other.reference:
            continue  # the reference is what tells identical rows apart
        record = db.get(Transaction, other.matched_transaction_id)
        # the same words in another account of the bank are other money
        if account_id and {other_account, record.bank_account_id} - {None, account_id}:
            continue
        return record
    return None
