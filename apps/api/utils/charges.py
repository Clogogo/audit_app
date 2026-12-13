"""Works out which charges each enrolled student owes and how much of each is
paid, for one term."""
from sqlalchemy.orm import Session

from models import Charge, Enrollment, StudentPayment, Transaction


def applies_to(charge: Charge, enrollment: Enrollment) -> bool:
    return charge.term_id == enrollment.term_id and (
        charge.class_code == enrollment.class_code or charge.student_id == enrollment.student_id
    )


def term_ledger(db: Session, term_id: int) -> dict[int, dict]:
    """{enrollment_id: {"charges": [(charge, paid)], "amount_paid": total,
    "receipts": [(student_payment, transaction)]}}.

    Money recorded against a charge counts toward that charge. Money with no
    charge (auto-matched bank credits), and anything over a charge's amount,
    fills the oldest unpaid charge of the same payment type. Auto-matched bank
    money still left over, whose type is only read off the narration, then fills
    any unpaid charge, school fees first. No charge ever shows more than its amount, and only
    income counts. ponytail: computed per request, store the allocation
    if a term ever has enough payments for this to be slow."""
    charges = db.query(Charge).filter(Charge.term_id == term_id).order_by(Charge.id).all()
    enrollments = db.query(Enrollment).filter(Enrollment.term_id == term_id).all()

    payments: dict[int, list[tuple[StudentPayment, Transaction]]] = {}
    for payment, tx in (
        db.query(StudentPayment, Transaction)
        .join(Transaction, StudentPayment.transaction_id == Transaction.id)
        .join(Enrollment, StudentPayment.enrollment_id == Enrollment.id)
        .filter(Enrollment.term_id == term_id, Transaction.type == "income")
        .order_by(StudentPayment.id)
        .all()
    ):
        payments.setdefault(payment.enrollment_id, []).append((payment, tx))

    ledger = {}
    for enrollment in enrollments:
        paid = {c.id: 0.0 for c in charges if applies_to(c, enrollment)}
        own = [c for c in charges if c.id in paid]
        amounts = {c.id: c.amount for c in own}
        pool: dict[str, float] = {}
        matched: dict[str, float] = {}  # auto-matched bank money, by the fee its narration suggests
        for payment, tx in payments.get(enrollment.id, []):
            spare = tx.amount
            if payment.charge_id in paid:
                applied = min(spare, max(amounts[payment.charge_id] - paid[payment.charge_id], 0))
                paid[payment.charge_id] += applied
                spare -= applied
            bucket = matched if payment.match_method == "exact_code" else pool
            bucket[payment.payment_type] = bucket.get(payment.payment_type, 0) + spare
        for money in (pool, matched):
            for charge in own:
                share = min(money.get(charge.payment_type, 0), max(charge.amount - paid[charge.id], 0))
                if share:
                    paid[charge.id] += share
                    money[charge.payment_type] -= share
        left = sum(matched.values())
        for charge in sorted(own, key=lambda c: c.payment_type != "school_fee"):
            share = min(left, max(charge.amount - paid[charge.id], 0))
            paid[charge.id] += share
            left -= share
        ledger[enrollment.id] = {
            "charges": [(c, paid[c.id]) for c in own],
            "amount_paid": sum(tx.amount for _, tx in payments.get(enrollment.id, [])),
            "receipts": payments.get(enrollment.id, []),
        }
    return ledger
