"""
Students — payment attribution only, no invoice/billing tracking (that was
deliberately dropped, see Phase 1 plan). A Student is a permanent identity;
Enrollment is where class/term placement lives, since that's what the
payment-reference code encodes and it changes every term as students are
promoted. StudentPayment links an existing income Transaction to the
Enrollment (and therefore Student) it belongs to.

Reuses the "transactions" permission — this is an attribution layer over
existing Transaction rows, not a separate access-controlled area.
"""
from datetime import date, datetime
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from database import get_db
from models import BankTransaction, Charge, Class, Enrollment, PaymentType, RejectedMatch, Student, StudentPayment, Term, Transaction
from utils.audit import AuditLogger, student_payment_values
from utils.auth import require_permission
from utils.charges import applies_to, term_ledger
from utils.hand_recorded import already_banked, bank_confirmed_ids, flag_if_hand_recorded, unassigned_bank_payments
from utils.idempotency import IdempotencyKeyHeader, reserve_idempotency_key
from routers.transactions import _log as log_transaction, remove_transaction
from utils.student_codes import (
    detect_payment_type,
    generate_payment_reference,
    next_serial_number,
    resolve_enrollment_from_code,
)


def _is_valid_payment_type(db: Session, payment_type: str) -> bool:
    return db.query(PaymentType).filter(PaymentType.key == payment_type, PaymentType.is_active.is_(True)).first() is not None

router = APIRouter(prefix="/students", tags=["students"], dependencies=[Depends(require_permission("transactions"))])


class StudentIn(BaseModel):
    name: str
    guardian_name: Optional[str] = None
    guardian_phone: Optional[str] = None
    is_active: bool = True


class StudentOut(BaseModel):
    id: int
    name: str
    guardian_name: Optional[str]
    guardian_phone: Optional[str]
    is_active: bool
    created_at: datetime
    current_payment_reference: Optional[str] = None

    class Config:
        from_attributes = True


class EnrollmentIn(BaseModel):
    term_id: int
    class_code: str


class StudentCreate(StudentIn):
    enroll: Optional[EnrollmentIn] = None   # add and enroll in one transaction


class EnrollmentOut(BaseModel):
    id: int
    student_id: int
    term_id: int
    class_code: str
    serial_number: int
    payment_reference: str
    created_at: datetime


class StudentPaymentIn(BaseModel):
    enrollment_id: int
    transaction_id: int
    charge_id: Optional[int] = None      # the payment this money is for
    payment_type: Optional[str] = None   # required only when charge_id is not given


class RecordPaymentIn(BaseModel):
    enrollment_id: int
    amount: float = Field(gt=0, allow_inf_nan=False)
    date: date
    charge_id: Optional[int] = None      # the payment this money is for
    payment_type: Optional[str] = None   # required only when charge_id is not given
    description: Optional[str] = None
    is_new_money: bool = False           # staff saw the matching bank payments: it is none of them


class ChargeStatusOut(BaseModel):
    id: int
    name: str
    payment_type: str
    amount: float
    paid: float


class ReceiptOut(BaseModel):
    """One lot of money counted against a student, so it can be undone."""
    id: int
    label: str
    amount: float
    date: date
    match_method: str


class EnrollmentForTermOut(BaseModel):
    enrollment_id: int
    student_id: int
    student_name: str
    class_code: str
    serial_number: int
    payment_reference: str
    charges: list[ChargeStatusOut] = []
    receipts: list[ReceiptOut] = []
    total_due: float = 0
    amount_paid: float = 0


class StudentPaymentOut(BaseModel):
    id: int
    enrollment_id: int
    transaction_id: int
    match_method: str
    payment_type: str
    created_at: datetime

    class Config:
        from_attributes = True


def _paid_for(used: dict[int, float], names: dict[int, str]) -> str:
    """What one lot of money actually paid, for its line under "Money received"."""
    if not used:
        return "Extra: no fee left to pay"
    if len(used) == 1:
        return names[next(iter(used))]
    return " + ".join(f"{names[i]} " + f"₦{amount:,.2f}".removesuffix(".00") for i, amount in used.items())


def _to_enrollment_out(enrollment: Enrollment, term: Term) -> EnrollmentOut:
    return EnrollmentOut(
        id=enrollment.id, student_id=enrollment.student_id, term_id=enrollment.term_id,
        class_code=enrollment.class_code, serial_number=enrollment.serial_number,
        payment_reference=generate_payment_reference(
            enrollment.class_code, term.academic_year, term.term_number, enrollment.serial_number,
        ),
        created_at=enrollment.created_at,
    )


def _current_payment_reference(student: Student) -> Optional[str]:
    """The payment reference for a student's most recent enrollment (by term
    start date), or None if they haven't been enrolled in any class yet."""
    if not student.enrollments:
        return None
    latest = max(student.enrollments, key=lambda e: e.term.start_date)
    if not latest.term.term_number or not latest.term.academic_year:
        return None
    return generate_payment_reference(
        latest.class_code, latest.term.academic_year, latest.term.term_number, latest.serial_number,
    )


def _to_student_out(student: Student) -> StudentOut:
    return StudentOut(
        id=student.id, name=student.name, guardian_name=student.guardian_name,
        guardian_phone=student.guardian_phone, is_active=student.is_active,
        created_at=student.created_at, current_payment_reference=_current_payment_reference(student),
    )


def _student_values(student: Student) -> dict:
    return {k: getattr(student, k) for k in ("name", "guardian_name", "guardian_phone", "is_active")}


@router.post("/", response_model=StudentOut, status_code=201)
def create_student(
    body: StudentCreate,
    db: Session = Depends(get_db),
    idempotency_key: Optional[str] = IdempotencyKeyHeader,
):
    reserve_idempotency_key(db, idempotency_key)
    student = Student(**body.model_dump(exclude={"enroll"}))
    db.add(student)
    db.flush()
    AuditLogger.log_create(db, "student", student.id, _student_values(student))
    if body.enroll:
        _enroll(db, student, body.enroll)
    db.commit()
    db.refresh(student)
    return _to_student_out(student)


@router.get("/", response_model=list[StudentOut])
def list_students(db: Session = Depends(get_db)):
    students = db.query(Student).order_by(Student.id).all()
    return [_to_student_out(s) for s in students]


@router.get("/enrollments", response_model=list[EnrollmentForTermOut])
def list_enrollments_for_term(term_id: int, db: Session = Depends(get_db)):
    """Enrollments for one term, student name included — backs the Students
    page's per-class-card view. Declared ahead of GET /{student_id} so
    "enrollments" is never mistaken for a student_id."""
    term = db.get(Term, term_id)
    if not term:
        raise HTTPException(404, "Term not found")

    rows = (
        db.query(Enrollment)
        .join(Student, Enrollment.student_id == Student.id)
        .filter(Enrollment.term_id == term_id)
        .order_by(Enrollment.class_code, Enrollment.serial_number)
        .all()
    )
    ledger = term_ledger(db, term_id)
    charge_names = {c.id: c.name for c in db.query(Charge).filter(Charge.term_id == term_id)}
    banked = {r[0] for r in bank_confirmed_ids(db)}

    return [
        EnrollmentForTermOut(
            enrollment_id=e.id, student_id=e.student_id, student_name=e.student.name,
            class_code=e.class_code, serial_number=e.serial_number,
            payment_reference=generate_payment_reference(
                e.class_code, term.academic_year, term.term_number, e.serial_number,
            ),
            charges=[
                ChargeStatusOut(id=c.id, name=c.name, payment_type=c.payment_type, amount=c.amount, paid=paid)
                for c, paid in ledger[e.id]["charges"]
            ],
            receipts=[
                ReceiptOut(
                    id=p.id, amount=tx.amount, date=tx.date,
                    # undoing bank-confirmed money only unlinks it, so don't call it "manual"
                    match_method="linked" if p.match_method == "manual" and tx.id in banked else p.match_method,
                    label=_paid_for(ledger[e.id]["paid_by"].get(p.id, {}), charge_names),
                )
                for p, tx in ledger[e.id]["receipts"]
            ],
            total_due=sum(c.amount for c, _ in ledger[e.id]["charges"]),
            amount_paid=ledger[e.id]["amount_paid"],
        )
        for e in rows
    ]


@router.get("/{student_id}", response_model=StudentOut)
def get_student(student_id: int, db: Session = Depends(get_db)):
    student = db.get(Student, student_id)
    if not student:
        raise HTTPException(404, "Student not found")
    return _to_student_out(student)


@router.patch("/{student_id}", response_model=StudentOut)
def update_student(student_id: int, body: StudentIn, db: Session = Depends(get_db)):
    student = db.get(Student, student_id)
    if not student:
        raise HTTPException(404, "Student not found")
    old = _student_values(student)
    for key, value in body.model_dump().items():
        setattr(student, key, value)
    if _student_values(student) != old:
        AuditLogger.log_update(db, "student", student.id, old, _student_values(student))
    db.commit()
    db.refresh(student)
    return _to_student_out(student)


def _enroll(db: Session, student: Student, body: EnrollmentIn) -> tuple[Enrollment, Term]:
    """Adds and audits without committing."""
    klass = db.query(Class).filter(Class.code == body.class_code, Class.is_active.is_(True)).first()
    if not klass:
        raise HTTPException(400, f"Unknown class code '{body.class_code}'")
    term = db.get(Term, body.term_id)
    if not term:
        raise HTTPException(404, "Term not found")
    if not term.term_number:
        raise HTTPException(400, f"Term '{term.name}' has no term_number set — cannot generate a payment reference")
    if not term.academic_year:
        raise HTTPException(400, f"Term '{term.name}' has no academic_year set — cannot assign a serial number")

    existing = db.query(Enrollment).filter(
        Enrollment.student_id == student.id, Enrollment.term_id == body.term_id,
    ).first()
    if existing:
        raise HTTPException(400, f"{student.name} is already enrolled in a class for this term")

    serial = next_serial_number(db, academic_year=term.academic_year, class_code=body.class_code)
    enrollment = Enrollment(student_id=student.id, term_id=body.term_id, class_code=body.class_code, serial_number=serial)
    db.add(enrollment)
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        raise HTTPException(400, "This student already has an enrollment for this term")
    AuditLogger.log_create(db, "enrollment", enrollment.id, {
        "student_id": student.id, "term_id": body.term_id, "class_code": body.class_code, "serial_number": serial,
    })
    return enrollment, term


@router.post("/{student_id}/enrollments", response_model=EnrollmentOut, status_code=201)
def create_enrollment(student_id: int, body: EnrollmentIn, db: Session = Depends(get_db)):
    student = db.get(Student, student_id)
    if not student:
        raise HTTPException(404, "Student not found")
    enrollment, term = _enroll(db, student, body)
    db.commit()
    db.refresh(enrollment)
    return _to_enrollment_out(enrollment, term)


@router.get("/{student_id}/payments", response_model=list[StudentPaymentOut])
def list_student_payments(student_id: int, db: Session = Depends(get_db)):
    return (
        db.query(StudentPayment)
        .join(Enrollment, StudentPayment.enrollment_id == Enrollment.id)
        .filter(Enrollment.student_id == student_id)
        .order_by(StudentPayment.id)
        .all()
    )


def _fee_for(db: Session, enrollment: Enrollment, charge_id: Optional[int], payment_type: Optional[str]) -> tuple[str, str]:
    """(payment_type, label) of what the money is for."""
    if charge_id is not None:
        charge = db.get(Charge, charge_id)
        if not charge or not applies_to(charge, enrollment):
            raise HTTPException(400, "This payment is not owed by this student")
        return charge.payment_type, charge.name
    if not payment_type or not _is_valid_payment_type(db, payment_type):
        raise HTTPException(400, f"Unknown payment type '{payment_type}'")
    return payment_type, payment_type


@router.post("/{student_id}/payments", response_model=StudentPaymentOut, status_code=201)
def match_student_payment(student_id: int, body: StudentPaymentIn, db: Session = Depends(get_db)):
    enrollment = db.get(Enrollment, body.enrollment_id)
    if not enrollment or enrollment.student_id != student_id:
        raise HTTPException(400, "This enrollment does not belong to this student")

    tx = db.get(Transaction, body.transaction_id)
    if not tx or tx.type != "income":
        raise HTTPException(400, "Only an income transaction can be a student's payment")

    if tx.duplicate_of_id and not tx.duplicate_reviewed:
        raise HTTPException(400, "This looks like a copy of money already recorded. Resolve it on the Duplicates page first.")

    existing = db.query(StudentPayment).filter(StudentPayment.transaction_id == body.transaction_id).first()
    if existing:
        raise HTTPException(400, f"Transaction {body.transaction_id} is already linked to another student")

    payment_type, _ = _fee_for(db, enrollment, body.charge_id, body.payment_type)
    payment = StudentPayment(
        enrollment_id=body.enrollment_id, transaction_id=body.transaction_id,
        match_method="linked", payment_type=payment_type, charge_id=body.charge_id,
    )
    db.add(payment)
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        raise HTTPException(400, "This transaction is already linked to another student")
    AuditLogger.log_create(db, "student_payment", payment.id, student_payment_values(payment))
    db.commit()
    db.refresh(payment)
    return payment


@router.post("/{student_id}/payments/record", response_model=StudentPaymentOut, status_code=201)
def record_payment(
    student_id: int,
    body: RecordPaymentIn,
    db: Session = Depends(get_db),
    idempotency_key: Optional[str] = IdempotencyKeyHeader,
):
    """Creates the income Transaction and its StudentPayment link together,
    atomically, so staff never need to visit the Transactions page first."""
    enrollment = db.get(Enrollment, body.enrollment_id)
    if not enrollment or enrollment.student_id != student_id:
        raise HTTPException(400, "This enrollment does not belong to this student")

    payment_type, label = _fee_for(db, enrollment, body.charge_id, body.payment_type)

    banked = already_banked(db, enrollment, body.amount, body.date)
    if banked:
        # Auto-Match skips suspected copies until someone has decided on them
        waiting = banked.duplicate_of_id and not banked.duplicate_reviewed
        raise HTTPException(400, "This money is already in the books from a bank import. " + (
            "It is waiting on the Duplicates page: decide there first." if waiting
            else "Use Auto-Match on the Classes page to give it to the student."))

    if not body.is_new_money:
        found = unassigned_bank_payments(db, enrollment, body.amount, body.date)
        if found:
            raise HTTPException(409, {
                "message": "The bank already shows money of this amount. Is it one of these?",
                "bank_payments": [
                    {"id": t.id, "date": str(t.date), "amount": t.amount, "description": t.description, "bank": t.bank}
                    for t in found
                ],
            })

    reserve_idempotency_key(db, idempotency_key)
    tx = Transaction(
        type="income", amount=body.amount, currency="NGN", category="School Fees",
        description=body.description or f"{enrollment.student.name} - {label}",
        date=body.date,
    )
    db.add(tx)
    db.flush()
    log_transaction(db, tx.id, "create", new={**body.model_dump(mode="json"), "description": tx.description})

    payment = StudentPayment(
        enrollment_id=body.enrollment_id, transaction_id=tx.id,
        match_method="manual", payment_type=payment_type, charge_id=body.charge_id,
    )
    db.add(payment)
    db.flush()
    AuditLogger.log_create(db, "student_payment", payment.id, student_payment_values(payment))
    db.commit()
    db.refresh(payment)
    return payment


@router.delete("/payments/{payment_id}", status_code=204)
def undo_payment(payment_id: int, db: Session = Depends(get_db)):
    """Reverses money recorded in error. "manual" payments came from Record
    money, so their income transaction goes too unless a bank line confirms
    it; a linked, auto-matched or bank-confirmed transaction is only unlinked."""
    payment = db.get(StudentPayment, payment_id)
    if not payment:
        raise HTTPException(404, "Payment not found")
    confirmed = bank_confirmed_ids(db).filter(BankTransaction.matched_transaction_id == payment.transaction_id).first()
    if payment.match_method == "manual" and payment.transaction and not confirmed:
        remove_transaction(db, payment.transaction)
    else:
        AuditLogger.log_delete(db, "student_payment", payment.id, student_payment_values(payment))
        if not db.get(RejectedMatch, (payment.transaction_id, payment.enrollment_id)):
            db.add(RejectedMatch(transaction_id=payment.transaction_id, enrollment_id=payment.enrollment_id))
        db.delete(payment)
    db.commit()


@router.post("/auto-match")
def auto_match_payments(db: Session = Depends(get_db)):
    """Scan unmatched income transactions for an embedded payment-reference
    code and link them to the student they belong to. Safe to re-run — a
    transaction already linked (to anyone) is skipped via the unique
    constraint on StudentPayment.transaction_id."""
    matched_transaction_ids = {row[0] for row in db.query(StudentPayment.transaction_id).all()}
    candidates = (
        db.query(Transaction)
        .filter(Transaction.type == "income", Transaction.id.notin_(matched_transaction_ids or [0]))
        .all()
    )

    rejected = set(db.query(RejectedMatch.transaction_id, RejectedMatch.enrollment_id).all())
    # inactive only means "don't suggest it": money owed under that name still arrives
    labels = dict(db.query(PaymentType.key, PaymentType.label).all())
    matched = held = 0
    for tx in candidates:
        enrollment = resolve_enrollment_from_code(db, tx.description)
        if not enrollment or (tx.id, enrollment.id) in rejected:
            continue
        if tx.duplicate_of_id and not tx.duplicate_reviewed:
            continue  # a suspected copy waits for the Duplicates page
        if flag_if_hand_recorded(db, tx):
            db.commit()
            held += 1
            continue
        payment = StudentPayment(
            enrollment_id=enrollment.id, transaction_id=tx.id,
            match_method="exact_code", payment_type=detect_payment_type(tx.description, labels),
        )
        db.add(payment)
        try:
            db.flush()
        except IntegrityError:
            db.rollback()
            continue
        AuditLogger.log_create(db, "student_payment", payment.id, student_payment_values(payment))
        db.commit()
        matched += 1

    return {"matched": matched, "checked": len(candidates), "held_for_review": held}
