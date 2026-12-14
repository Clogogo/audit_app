"""
Families — students whose parent pays for them together. A family has its own
payment code; money carrying it clears one child's fees at a time (see
utils/charges.full_ledger).

Reuses the "transactions" permission, same as students.py.
"""
import re
from datetime import date
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from database import get_db
from models import Class, Enrollment, Family, FamilyMember, Student, StudentPayment, Term
from routers.students import FeeNames, RecordPaymentIn, StudentPaymentIn, StudentPaymentOut, link_money, record_money
from utils.audit import AuditLogger
from utils.auth import require_permission
from utils.charges import full_ledger
from utils.hand_recorded import bank_confirmed_ids
from utils.idempotency import IdempotencyKeyHeader
from utils.student_codes import generate_payment_reference

router = APIRouter(prefix="/families", tags=["families"], dependencies=[Depends(require_permission("transactions"))])


class FamilyIn(BaseModel):
    model_config = {"str_strip_whitespace": True}

    name: str = Field(min_length=1, max_length=100)
    guardian_name: Optional[str] = Field(default=None, max_length=200)
    guardian_phone: Optional[str] = Field(default=None, max_length=50)
    student_ids: list[int] = Field(min_length=2)   # in the order they are paid


class FamilyOut(BaseModel):
    id: int
    name: str
    prefix: str
    guardian_name: Optional[str]
    guardian_phone: Optional[str]
    student_ids: list[int]


class FamilyMemberOut(BaseModel):
    student_id: int
    student_name: str
    class_code: Optional[str]          # None: not enrolled this term
    payment_reference: Optional[str]
    discounted: bool = False
    total_due: float = 0
    paid: float = 0
    owing: float = 0                   # this term's and earlier


class FamilyReceiptOut(BaseModel):
    id: int
    label: str
    amount: float
    date: date
    match_method: str


class FamilyTermOut(FamilyOut):
    payment_reference: Optional[str]   # None until a member is enrolled
    members: list[FamilyMemberOut]
    total_due: float
    paid: float
    owing: float
    credit: float
    receipts: list[FamilyReceiptOut]


class FamilyLinkIn(BaseModel):
    term_id: int
    transaction_id: int


class FamilyPaymentIn(BaseModel):
    term_id: int
    amount: float = Field(gt=0, allow_inf_nan=False)
    date: date
    description: Optional[str] = None
    is_new_money: bool = False


def _out(family: Family) -> FamilyOut:
    return FamilyOut(
        id=family.id, name=family.name, prefix=family.prefix, guardian_name=family.guardian_name,
        guardian_phone=family.guardian_phone, student_ids=[m.student_id for m in family.members],
    )


def _values(family: Family) -> dict:
    return _out(family).model_dump()


def _prefix(db: Session, name: str) -> str:
    """Three letters of the name that no class code uses, so a code is never read as a class's."""
    letters = re.sub(r"[^A-Z]", "", name.upper())
    taken = {r[0] for r in db.query(Class.code)}
    for candidate in (letters[:3], "F" + letters[:2], "FAM", "FMY"):
        if candidate and candidate not in taken:
            return candidate
    raise HTTPException(400, "Could not make a payment code for this family name")


def _set_members(db: Session, family: Family, student_ids: list[int]) -> None:
    if len(set(student_ids)) != len(student_ids):
        raise HTTPException(400, "A student is listed twice")
    for student_id in student_ids:
        student = db.get(Student, student_id)
        if not student:
            raise HTTPException(404, "Student not found")
        other = db.query(Family.name).join(FamilyMember).filter(
            FamilyMember.student_id == student_id, Family.id != family.id).scalar()
        if other:
            raise HTTPException(400, f"{student.name} is already in {other}")
    kept = {m.student_id: m for m in family.members}
    # money is shared out live, so dropping a child would move what was paid for them
    if set(kept) - set(student_ids) and db.query(StudentPayment.id).filter(StudentPayment.family_id == family.id).first():
        raise HTTPException(400, f"Money has been recorded for {family.name}, so students can't be removed from it")
    members = [kept.get(i) or FamilyMember(student_id=i) for i in student_ids]
    for position, member in enumerate(members):
        member.position = position
    family.members = members


@router.get("/", response_model=list[FamilyOut])
def list_families(db: Session = Depends(get_db)):
    return [_out(f) for f in db.query(Family).order_by(Family.name)]


@router.post("/", response_model=FamilyOut, status_code=201)
def create_family(body: FamilyIn, db: Session = Depends(get_db)):
    family = Family(name=body.name, prefix=_prefix(db, body.name),
                    guardian_name=body.guardian_name, guardian_phone=body.guardian_phone)
    db.add(family)
    db.flush()
    _set_members(db, family, body.student_ids)
    db.flush()
    AuditLogger.log_create(db, "family", family.id, _values(family))
    db.commit()
    return _out(family)


@router.patch("/{family_id}", response_model=FamilyOut)
def update_family(family_id: int, body: FamilyIn, db: Session = Depends(get_db)):
    family = db.get(Family, family_id)
    if not family:
        raise HTTPException(404, "Family not found")
    old = _values(family)
    family.name, family.guardian_name, family.guardian_phone = body.name, body.guardian_name, body.guardian_phone
    _set_members(db, family, body.student_ids)
    db.flush()
    if _values(family) != old:
        AuditLogger.log_update(db, "family", family.id, old, _values(family))
    db.commit()
    return _out(family)


@router.delete("/{family_id}", status_code=204)
def delete_family(family_id: int, db: Session = Depends(get_db)):
    family = db.get(Family, family_id)
    if not family:
        raise HTTPException(404, "Family not found")
    if db.query(StudentPayment).filter(StudentPayment.family_id == family_id).first():
        raise HTTPException(400, f"Money has been recorded for {family.name}, so it can't be deleted")
    AuditLogger.log_delete(db, "family", family.id, _values(family))
    db.delete(family)
    db.commit()


@router.get("/term/{term_id}", response_model=list[FamilyTermOut])
def families_for_term(term_id: int, db: Session = Depends(get_db)):
    term = db.get(Term, term_id)
    if not term:
        raise HTTPException(404, "Term not found")
    ledger = full_ledger(db)
    here = {v["enrollment"].student_id: v for v in ledger.values() if v["enrollment"].term_id == term_id}
    names = FeeNames(db)
    banked = {r[0] for r in bank_confirmed_ids(db)}

    out = []
    for family in db.query(Family).order_by(Family.name):
        members, anchor = [], None
        for member in family.members:
            entry = here.get(member.student_id)
            if not entry:
                members.append(FamilyMemberOut(student_id=member.student_id, student_name=member.student.name,
                                               class_code=None, payment_reference=None))
                continue
            e = entry["enrollment"]
            anchor = anchor or e
            members.append(FamilyMemberOut(
                student_id=member.student_id, student_name=member.student.name, class_code=e.class_code,
                payment_reference=generate_payment_reference(
                    e.class_code, term.academic_year, term.term_number, e.serial_number),
                discounted=bool(e.discount_type), total_due=entry["total_due"], paid=entry["paid"],
                owing=round(entry["brought_forward"] + entry["total_due"] - entry["paid"], 2),
            ))
        first = next(iter(ledger.values()), None)
        receipts = first["family_receipts"].get(family.id, []) if first else []
        spare = sum(lot[2] for lot in first["family_lots"].get(family.id, [])) if first else 0
        out.append(FamilyTermOut(
            **_values(family),
            payment_reference=generate_payment_reference(
                family.prefix, term.academic_year, term.term_number, family.id) if anchor else None,
            members=members,
            total_due=round(sum(m.total_due for m in members), 2),
            paid=round(sum(m.paid for m in members), 2),
            owing=round(sum(m.owing for m in members), 2),
            credit=round(spare, 2),
            receipts=[
                FamilyReceiptOut(
                    id=p.id, amount=tx.amount, date=tx.date,
                    match_method="linked" if p.match_method == "manual" and tx.id in banked else p.match_method,
                    label=names.paid_for(first["paid_by"].get(p.id, {}), ledger),
                )
                for p, tx in receipts
            ],
        ))
    return out


def _anchor(db: Session, family_id: int, term_id: int) -> tuple[Family, Enrollment]:
    """The family and the enrollment its money for this term is filed under."""
    family = db.get(Family, family_id)
    if not family:
        raise HTTPException(404, "Family not found")
    enrolled = {e.student_id: e for e in db.query(Enrollment).filter(Enrollment.term_id == term_id)}
    anchor = next((enrolled[m.student_id] for m in family.members if m.student_id in enrolled), None)
    if not anchor:
        raise HTTPException(400, "Enroll a child of this family in this term first")
    return family, anchor


@router.post("/{family_id}/payments", response_model=StudentPaymentOut, status_code=201)
def link_family_payment(family_id: int, body: FamilyLinkIn, db: Session = Depends(get_db)):
    """Gives money already in the books to the whole family."""
    family, anchor = _anchor(db, family_id, body.term_id)
    return link_money(db, anchor.student_id, StudentPaymentIn(
        enrollment_id=anchor.id, transaction_id=body.transaction_id, payment_type="school_fee"), family=family)


@router.post("/{family_id}/payments/record", response_model=StudentPaymentOut, status_code=201)
def record_family_payment(
    family_id: int,
    body: FamilyPaymentIn,
    db: Session = Depends(get_db),
    idempotency_key: Optional[str] = IdempotencyKeyHeader,
):
    """Money typed in by hand for the whole family."""
    family, anchor = _anchor(db, family_id, body.term_id)
    payment = RecordPaymentIn(
        enrollment_id=anchor.id, payment_type="school_fee", amount=body.amount, date=body.date,
        description=body.description, is_new_money=body.is_new_money,
    )
    return record_money(db, anchor.student_id, payment, idempotency_key, family=family)
