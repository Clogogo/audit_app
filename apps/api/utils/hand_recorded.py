"""Stops the same money being counted twice: once typed in with "Record money"
and again when the bank statement that contains it is imported."""
from datetime import timedelta
from typing import Optional

from sqlalchemy import and_, or_
from sqlalchemy.orm import Session

from models import BankTransaction, Enrollment, FamilyMember, RejectedMatch, StudentPayment, Transaction
from utils.transaction_splits import effective_transaction_filter
from utils.student_codes import resolve_code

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
    direct = db.query(BankTransaction.matched_transaction_id.label("transaction_id")).filter(
        BankTransaction.matched_transaction_id.isnot(None)
    )
    split_children = db.query(Transaction.id.label("transaction_id")).join(
        BankTransaction, BankTransaction.matched_transaction_id == Transaction.split_parent_id
    ).filter(Transaction.split_parent_id.isnot(None))
    return direct.union(split_children)


def is_bank_confirmed(db: Session, transaction_id: int) -> bool:
    tx = db.get(Transaction, transaction_id)
    if not tx:
        return False
    parent_id = tx.split_parent_id or tx.id
    return db.query(BankTransaction.id).filter(BankTransaction.matched_transaction_id == parent_id).first() is not None


def _payers(db: Session, student_id: int, family: bool) -> set[int]:
    """Whose money it could be: the student, and for family money their relatives too."""
    ids = {student_id}
    if family:
        family_id = db.query(FamilyMember.family_id).filter(FamilyMember.student_id == student_id).scalar()
        if family_id:
            ids |= {r[0] for r in db.query(FamilyMember.student_id).filter(FamilyMember.family_id == family_id)}
    return ids


def flag_if_hand_recorded(db: Session, tx: Transaction) -> bool:
    """If bank transaction `tx` looks like money already recorded by hand, puts
    the pair in the Duplicates queue for a person to decide. Does not commit."""
    if tx.type != "income" or tx.split_lines or tx.duplicate_reviewed or tx.duplicate_of_id:
        return False
    query = _same_money(
        db.query(Transaction).filter(effective_transaction_filter()).join(StudentPayment, StudentPayment.transaction_id == Transaction.id),
        tx.amount, tx.date,
    ).filter(
        StudentPayment.match_method == "manual", Transaction.id != tx.id,
        # one the bank already confirmed is not waiting for its bank copy
        Transaction.id.notin_(bank_confirmed_ids(db)),
    )
    # a payment code in the narration says whose money it is
    found, named_family = resolve_code(db, tx.description)
    if found:
        relatives = _payers(db, found.student_id, True)
        # by student, not term: payers reuse last term's code
        query = query.join(Enrollment, Enrollment.id == StudentPayment.enrollment_id).filter(or_(
            Enrollment.student_id.in_(relatives if named_family else {found.student_id}),
            and_(StudentPayment.family_id.isnot(None), Enrollment.student_id.in_(relatives)),
        ))
    claimed = {r[0] for r in db.query(Transaction.duplicate_of_id).filter(Transaction.duplicate_of_id.isnot(None))}
    twin = next((t for t in query.order_by(Transaction.id) if t.id not in claimed), None)
    if not twin:
        return False
    from routers.duplicates import mark_as_duplicates  # routers import this module
    mark_as_duplicates(db, tx, twin, 0.5)
    twin.duplicate_reviewed = False  # both sides of the pair must show in the queue
    db.flush()  # so the next row of the same import sees this twin as taken
    return True


def belongs_to_other(db: Session, tx: Transaction, enrollment: Enrollment, family: bool = False) -> bool:
    """True when `tx` is recorded for, or names, a different payer. `family`:
    the money in hand is the whole family's."""
    owner = (
        db.query(Enrollment.student_id, StudentPayment.family_id)
        .join(StudentPayment, StudentPayment.enrollment_id == Enrollment.id)
        .filter(StudentPayment.transaction_id == tx.id)
        .first()
    )
    if owner:
        student_id, family = owner[0], family or bool(owner[1])
    else:
        named, named_family = resolve_code(db, tx.description)
        # a match someone undid says the code in the narration was wrong
        if not named or db.get(RejectedMatch, (tx.id, named.id)):
            return False
        student_id, family = named.student_id, family or bool(named_family)
    return student_id not in _payers(db, enrollment.student_id, family)


def unassigned_bank_payments(db: Session, enrollment: Enrollment, amount: float, on,
                             family: bool = False) -> list[Transaction]:
    """Bank money of this amount, around this date, that no student has yet and
    that could be what is about to be typed in."""
    linked = db.query(StudentPayment.transaction_id)
    # undone matches stay in: the undo may have been the mistake, and Auto-Match won't redo it
    candidates = _same_money(db.query(Transaction).filter(effective_transaction_filter()), amount, on).filter(
        Transaction.id.notin_(linked),
        or_(Transaction.bank.isnot(None), Transaction.id.in_(bank_confirmed_ids(db))),
        or_(Transaction.duplicate_of_id.is_(None), Transaction.duplicate_reviewed.is_(True)),
    ).order_by(Transaction.date, Transaction.id)
    return [tx for tx in candidates if not belongs_to_other(db, tx, enrollment, family)]


def already_banked(db: Session, enrollment: Enrollment, amount: float, on,
                   family: bool = False) -> Optional[Transaction]:
    """The unlinked bank credit, carrying this payer's code, that already covers
    the money about to be typed in."""
    linked = db.query(StudentPayment.transaction_id)
    # a match someone undid for this student or a relative is not their money
    rejected = (
        db.query(RejectedMatch.transaction_id)
        .join(Enrollment, Enrollment.id == RejectedMatch.enrollment_id)
        .filter(Enrollment.student_id.in_(_payers(db, enrollment.student_id, True)))
    )
    candidates = _same_money(db.query(Transaction).filter(effective_transaction_filter()), amount, on).filter(
        Transaction.id.notin_(linked), Transaction.id.notin_(rejected),
    )
    for tx in candidates:
        found, named_family = resolve_code(db, tx.description)
        if found and found.student_id in _payers(db, enrollment.student_id, family or bool(named_family)):
            return tx
    return None
