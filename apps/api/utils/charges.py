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
    "receipts": [(student_payment, transaction)],
    "paid_by": {student_payment_id: {charge_id: amount}}}}.

    Money recorded against a charge counts toward that charge. Money with no
    charge (auto-matched bank credits), and anything over a charge's amount,
    fills the oldest unpaid charge of the same payment type. Money still left
    over then fills any unpaid charge, school fees first. No charge ever shows
    more than its amount, and only income counts. ponytail: computed per request, store the allocation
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
        pool: list[list] = []  # [payment id, payment type, money not yet applied]
        paid_by: dict[int, dict[int, float]] = {}

        def apply(payment_id: int, charge_id: int, money: float) -> float:
            # to kobo each time, or float crumbs spill onto fees nobody paid
            share = round(min(money, max(amounts[charge_id] - paid[charge_id], 0)), 2)
            if share:
                paid[charge_id] = round(paid[charge_id] + share, 2)
                used = paid_by.setdefault(payment_id, {})
                used[charge_id] = round(used.get(charge_id, 0) + share, 2)
            return share

        for payment, tx in payments.get(enrollment.id, []):
            spare = tx.amount
            if payment.charge_id in paid:
                spare -= apply(payment.id, payment.charge_id, spare)
            pool.append([payment.id, payment.payment_type, spare])
        for charge in own:
            for lot in pool:
                if lot[1] == charge.payment_type:
                    lot[2] -= apply(lot[0], charge.id, lot[2])
        for charge in sorted(own, key=lambda c: c.payment_type != "school_fee"):
            for lot in pool:
                lot[2] -= apply(lot[0], charge.id, lot[2])
        ledger[enrollment.id] = {
            "charges": [(c, paid[c.id]) for c in own],
            "amount_paid": round(sum(tx.amount for _, tx in payments.get(enrollment.id, [])), 2),
            "receipts": payments.get(enrollment.id, []),
            "paid_by": paid_by,
        }
    return ledger
