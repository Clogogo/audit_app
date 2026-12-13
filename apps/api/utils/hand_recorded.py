"""Stops the same money being counted twice: once typed in with "Record money"
and again when the bank statement that contains it is imported."""
from datetime import timedelta
from typing import Optional

from sqlalchemy import or_
from sqlalchemy.orm import Session

from models import BankTransaction, Enrollment, RejectedMatch, StudentPayment, Transaction
from utils.student_codes import resolve_enrollment_from_code

# Days a bank value date may sit either side of the date staff typed in.
_WINDOW = timedelta(days=7)


def _same_money(query, amount: float, on):
    return query.filter(
        Transaction.type == "income",
        Transaction.amount.between(amount - 0.01, amount + 0.01),
        Transaction.date.between(on - _WINDOW, on + _WINDOW),
    )


def bank_confirmed_ids(db: Session):
    """Ids of transactions that a bank statement line is matched to."""
    return db.query(BankTransaction.matched_transaction_id).filter(BankTransaction.matched_transaction_id.isnot(None))


def flag_if_hand_recorded(db: Session, tx: Transaction) -> bool:
    """If bank transaction `tx` looks like money already recorded by hand, puts
    the pair in the Duplicates queue for a person to decide. Does not commit."""
    if tx.type != "income" or tx.duplicate_reviewed or tx.duplicate_of_id:
        return False
    query = _same_money(
        db.query(Transaction).join(StudentPayment, StudentPayment.transaction_id == Transaction.id),
        tx.amount, tx.date,
    ).filter(
        StudentPayment.match_method == "manual", Transaction.id != tx.id,
        # one the bank already confirmed is not waiting for its bank copy
        Transaction.id.notin_(bank_confirmed_ids(db)),
    )
    # a payment code in the narration says whose money it is
    enrollment = resolve_enrollment_from_code(db, tx.description)
    if enrollment:
        # by student, not term: payers reuse last term's code
        query = query.join(Enrollment, Enrollment.id == StudentPayment.enrollment_id).filter(
            Enrollment.student_id == enrollment.student_id,
        )
    claimed = {r[0] for r in db.query(Transaction.duplicate_of_id).filter(Transaction.duplicate_of_id.isnot(None))}
    twin = next((t for t in query.order_by(Transaction.id) if t.id not in claimed), None)
    if not twin:
        return False
    from routers.duplicates import mark_as_duplicates  # routers import this module
    mark_as_duplicates(db, tx, twin, 0.5)
    twin.duplicate_reviewed = False  # both sides of the pair must show in the queue
    db.flush()  # so the next row of the same import sees this twin as taken
    return True


def belongs_to_other(db: Session, tx: Transaction, enrollment: Enrollment) -> bool:
    """True when `tx` is recorded for, or names, a different student."""
    owner = (
        db.query(Enrollment.student_id)
        .join(StudentPayment, StudentPayment.enrollment_id == Enrollment.id)
        .filter(StudentPayment.transaction_id == tx.id)
        .scalar()
    )
    if owner is None:
        named = resolve_enrollment_from_code(db, tx.description)
        # a match someone undid says the code in the narration was wrong
        owner = named.student_id if named and not db.get(RejectedMatch, (tx.id, named.id)) else None
    return owner is not None and owner != enrollment.student_id


def unassigned_bank_payments(db: Session, enrollment: Enrollment, amount: float, on) -> list[Transaction]:
    """Bank money of this amount, around this date, that no student has yet and
    that could be what is about to be typed in."""
    linked = db.query(StudentPayment.transaction_id)
    # undone matches stay in: the undo may have been the mistake, and Auto-Match won't redo it
    candidates = _same_money(db.query(Transaction), amount, on).filter(
        Transaction.id.notin_(linked),
        or_(Transaction.bank.isnot(None), Transaction.id.in_(bank_confirmed_ids(db))),
        or_(Transaction.duplicate_of_id.is_(None), Transaction.duplicate_reviewed.is_(True)),
    ).order_by(Transaction.date, Transaction.id)
    return [tx for tx in candidates if not belongs_to_other(db, tx, enrollment)]


def already_banked(db: Session, enrollment: Enrollment, amount: float, on) -> Optional[Transaction]:
    """The unlinked bank credit, carrying this student's payment code, that
    already covers the money about to be typed in."""
    linked = db.query(StudentPayment.transaction_id)
    # a match someone undid for this student is not their money
    rejected = (
        db.query(RejectedMatch.transaction_id)
        .join(Enrollment, Enrollment.id == RejectedMatch.enrollment_id)
        .filter(Enrollment.student_id == enrollment.student_id)
    )
    candidates = _same_money(db.query(Transaction), amount, on).filter(
        Transaction.id.notin_(linked), Transaction.id.notin_(rejected),
    )
    for tx in candidates:
        found = resolve_enrollment_from_code(db, tx.description)
        if found and found.student_id == enrollment.student_id:
            return tx
    return None
