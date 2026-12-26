"""A student's statement of account: what they were charged and what they paid."""
from datetime import date
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session

from database import get_db
from models import Charge, Enrollment, Student, StudentPayment, Term, Transaction
from routers.students import money_label
from utils.auth import require_permission
from utils.charges import applies_to, full_ledger
from utils.hand_recorded import bank_confirmed_ids
from utils.student_codes import generate_payment_reference
from utils.transaction_splits import effective_transaction_filter

router = APIRouter(prefix="/students", tags=["students"], dependencies=[Depends(require_permission("transactions"))])


class StudentStatementLineOut(BaseModel):
    id: str
    date: date
    term: str
    description: str
    reference: Optional[str] = None
    debit: float = 0
    credit: float = 0
    match_method: Optional[str] = None
    bank_confirmed: bool = False
    allocation: Optional[str] = None


class StudentStatementOut(BaseModel):
    student_id: int
    student_name: str
    lines: list[StudentStatementLineOut]


@router.get("/{student_id}/statement", response_model=StudentStatementOut)
def get_student_statement(student_id: int, db: Session = Depends(get_db)):
    """A chronological SOA from the same charge/payment ledger shown in Classes."""
    student = db.get(Student, student_id)
    if not student:
        raise HTTPException(404, "Student not found")

    enrollments = (
        db.query(Enrollment)
        .join(Term, Enrollment.term_id == Term.id)
        .filter(Enrollment.student_id == student_id)
        .order_by(Term.start_date, Enrollment.id)
        .all()
    )
    ledger = full_ledger(db)
    banked = {row[0] for row in bank_confirmed_ids(db)}
    lines: list[StudentStatementLineOut] = []

    for enrollment in enrollments:
        entry = ledger[enrollment.id]
        for charge in db.query(Charge).filter(Charge.term_id == enrollment.term_id).order_by(Charge.id):
            if not applies_to(charge, enrollment):
                continue
            amount = entry["due"].get(charge.id, 0)
            discount = round(charge.amount - amount, 2)
            lines.append(StudentStatementLineOut(
                id=f"charge-{enrollment.id}-{charge.id}",
                date=charge.created_at.date(), term=enrollment.term.name,
                description=charge.name + (f" (discount {money_label(discount)})" if discount else ""),
                reference=generate_payment_reference(
                    enrollment.class_code, enrollment.term.academic_year,
                    enrollment.term.term_number, enrollment.serial_number,
                ), debit=amount,
            ))

    payments = (
        db.query(StudentPayment, Transaction, Enrollment, Term)
        .join(Transaction, StudentPayment.transaction_id == Transaction.id)
        .join(Enrollment, StudentPayment.enrollment_id == Enrollment.id)
        .join(Term, Enrollment.term_id == Term.id)
        .filter(Transaction.type == "income", effective_transaction_filter())
        .order_by(Transaction.date, Transaction.id)
        .all()
    )
    for payment, transaction, source_enrollment, source_term in payments:
        used = ledger[source_enrollment.id]["paid_by"].get(payment.id, {})
        parts = []
        for (enrollment_id, charge_id), amount in used.items():
            target = ledger[enrollment_id]["enrollment"]
            if target.student_id == student_id:
                charge = db.get(Charge, charge_id)
                parts.append((target, charge, amount))
        allocated = round(sum(amount for _, _, amount in parts), 2)
        is_family = payment.family_id is not None
        if is_family:
            if not allocated:
                continue
            amount = allocated
            label = f"Family payment allocation · {transaction.description}"
        elif source_enrollment.student_id == student_id:
            amount = transaction.amount
            label = transaction.description
        else:
            continue
        allocation = "; ".join(
            f"{target.term.name} · {charge.name}: {money_label(share)}"
            for target, charge, share in parts
        )
        if not is_family and amount > allocated:
            extra = round(amount - allocated, 2)
            allocation = (allocation + "; " if allocation else "") + f"Unallocated credit: {money_label(extra)}"
        lines.append(StudentStatementLineOut(
            id=f"payment-{payment.id}", date=transaction.date,
            term=source_term.name, description=label,
            reference=generate_payment_reference(
                source_enrollment.class_code, source_term.academic_year,
                source_term.term_number, source_enrollment.serial_number,
            ), credit=amount, match_method=payment.match_method,
            bank_confirmed=transaction.id in banked, allocation=allocation or None,
        ))

    lines.sort(key=lambda line: (line.date, 0 if line.debit else 1, line.id))
    return StudentStatementOut(student_id=student.id, student_name=student.name, lines=lines)
