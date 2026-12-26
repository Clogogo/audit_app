"""What is still unfinished for each fee payment. It is complete once the money
is on a bank statement, belongs to a student and has its receipt uploaded."""
import base64
from datetime import date
from typing import Optional

from fastapi import APIRouter, Depends, File, Form, HTTPException, Response, UploadFile
from pydantic import BaseModel
from sqlalchemy import and_, or_
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from database import get_db
from models import Enrollment, Student, StudentPayment, Term, Transaction
from utils.audit import AuditLogger, student_payment_values
from utils.auth import require_permission
from utils.hand_recorded import bank_confirmed_ids
from utils.terms import accounting_period
from utils.transaction_splits import effective_transaction_filter

router = APIRouter(prefix="/payment-checklist", tags=["payment-checklist"],
                   dependencies=[Depends(require_permission("transactions"))])

MAX_RECEIPT_BYTES = 1024 * 1024  # the web app shrinks photos before sending them
# money that never comes from a parent, so it is not waiting for a student
NOT_SCHOOL_MONEY = ("Investment", "Loans", "Director's Loan", "Refund")
_PHOTO_SIGNATURES = {"image/png": b"\x89PNG\r\n\x1a\n", "image/jpeg": b"\xff\xd8\xff"}


class ChecklistRow(BaseModel):
    transaction_id: int
    date: date
    amount: float
    description: str
    payment_id: Optional[int]
    student_id: Optional[int]
    student_name: Optional[str]
    class_code: Optional[str]
    verified: bool
    receipt_number: Optional[str]
    complete: bool


@router.get("", response_model=list[ChecklistRow])
def checklist(term_id: Optional[int] = None, db: Session = Depends(get_db)):
    """Every payment given to a student, and other income that could still be a school payment."""
    query = (
        db.query(Transaction, StudentPayment, Enrollment.class_code, Student.id, Student.name)
        .outerjoin(StudentPayment, StudentPayment.transaction_id == Transaction.id)
        .outerjoin(Enrollment, Enrollment.id == StudentPayment.enrollment_id)
        .outerjoin(Student, Student.id == Enrollment.student_id)
        .filter(or_(
            StudentPayment.id.isnot(None),
            and_(Transaction.type == "income", effective_transaction_filter(),
                 Transaction.category.notin_(NOT_SCHOOL_MONEY),
                 # a suspected copy is settled on the Duplicates page first
                 or_(Transaction.duplicate_of_id.is_(None), Transaction.duplicate_reviewed.is_(True))),
        ))
    )
    if term_id is not None:
        term = db.get(Term, term_id)
        if not term:
            raise HTTPException(404, "Term not found")
        query = query.filter(Transaction.date.between(*accounting_period(db, term)))

    confirmed = {row[0] for row in db.execute(bank_confirmed_ids(db).statement)}
    rows = [
        ChecklistRow(
            transaction_id=tx.id, date=tx.date, amount=tx.amount, description=tx.description,
            payment_id=payment.id if payment else None,
            student_id=student_id, student_name=student_name, class_code=class_code,
            verified=tx.id in confirmed,
            receipt_number=payment.receipt_number if payment else None,
            complete=bool(payment and payment.receipt_number and tx.id in confirmed),
        )
        for tx, payment, class_code, student_id, student_name in query
    ]
    return sorted(rows, key=lambda r: (r.complete, -r.date.toordinal(), -r.transaction_id))


def _payment(db: Session, payment_id: int) -> StudentPayment:
    payment = db.get(StudentPayment, payment_id)
    if not payment:
        raise HTTPException(404, "Payment not found")
    return payment


@router.post("/{payment_id}/receipt")
def upload_receipt(
    payment_id: int,
    receipt_number: str = Form(...),
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
):
    """Uploading the receipt is what marks it as issued. Uploading again replaces it."""
    content = file.file.read(MAX_RECEIPT_BYTES + 1)
    return {"receipt_number": attach_receipt(db, _payment(db, payment_id), receipt_number, content)}


def attach_receipt(db: Session, payment: StudentPayment, receipt_number: str, content: bytes) -> str:
    """Checks and saves a receipt photo on a payment. Commits."""
    number = receipt_number.strip()
    if not 0 < len(number) <= 30:
        raise HTTPException(400, "Enter the receipt number (up to 30 characters)")
    if len(content) > MAX_RECEIPT_BYTES:
        raise HTTPException(413, "Photo too large (limit 1MB)")
    mime = next((m for m, sig in _PHOTO_SIGNATURES.items() if content.startswith(sig)), None)
    if not mime:
        raise HTTPException(400, "Upload a JPG or PNG photo of the receipt")

    taken = HTTPException(409, f"Receipt {number} is already used for another payment")
    if db.query(StudentPayment.id).filter(
        StudentPayment.receipt_number == number, StudentPayment.id != payment.id,
    ).first():
        raise taken

    old = student_payment_values(payment)
    payment.receipt_number, payment.receipt_mime = number, mime
    payment.receipt_data = base64.b64encode(content).decode("ascii")
    AuditLogger.log_update(db, "student_payment", payment.id, old, student_payment_values(payment))
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise taken
    return number


@router.get("/{payment_id}/receipt")
def receipt_photo(payment_id: int, db: Session = Depends(get_db)):
    payment = _payment(db, payment_id)
    if not payment.receipt_data:
        raise HTTPException(404, "No receipt uploaded")
    return Response(base64.b64decode(payment.receipt_data), media_type=payment.receipt_mime,
                    headers={"X-Content-Type-Options": "nosniff", "Cache-Control": "private, no-store"})
