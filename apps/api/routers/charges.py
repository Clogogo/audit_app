"""
Charges — what the UI calls a "payment": a fee owed by a whole class or by one
student, for one term. A class or student can have any number of them.

Reuses the "transactions" permission, same as students.py/classes.py.
"""
import json
import re
from itertools import count
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field, model_validator
from sqlalchemy.orm import Session

from database import get_db
from models import Charge, Class, Enrollment, PaymentType, Student, StudentPayment, Term
from utils.audit import AuditLogger, payment_type_values
from utils.auth import require_permission
from utils.charges import term_ledger
from utils.student_codes import same_name_key

router = APIRouter(prefix="/charges", tags=["charges"], dependencies=[Depends(require_permission("transactions"))])


class ChargeUpdate(BaseModel):
    model_config = {"str_strip_whitespace": True}

    name: str = Field(min_length=1, max_length=100)
    amount: float = Field(gt=0, allow_inf_nan=False)


class NewCharge(ChargeUpdate):
    payment_type: Optional[str] = None   # left out, the payment's name is its type
    active: bool = True                  # for a new name: offer it again


class ChargeIn(NewCharge):
    term_id: int
    class_code: Optional[str] = None
    student_id: Optional[int] = None

    @model_validator(mode="after")
    def _one_target(self):
        if (self.class_code is None) == (self.student_id is None):
            raise ValueError("Choose either a class or a student")
        return self


class ChargeOut(BaseModel):
    id: int
    name: str
    amount: float
    payment_type: str
    term_id: int
    class_code: Optional[str]
    student_id: Optional[int]
    target_name: str
    student_count: int
    collected: float
    removable: bool
    expected: float   # after discounts


def require_payment_type(db: Session, key: str) -> None:
    if not db.query(PaymentType).filter(PaymentType.key == key, PaymentType.is_active.is_(True)).first():
        raise HTTPException(400, f"Unknown payment type '{key}'")


def find_type_named(db: Session, label: str) -> Optional[PaymentType]:
    # compared in Python (the list is short): plurals and capitals don't make a new name
    wanted = same_name_key(label)
    return next((t for t in db.query(PaymentType).order_by(PaymentType.id) if same_name_key(t.label) == wanted), None)


def type_for_name(db: Session, name: str, active: bool) -> str:
    """The key of the payment type called `name`, adding it if there is none."""
    label = name.strip()
    found = find_type_named(db, label)
    if not found:
        # payments can be called something their saved type isn't; the first of the name
        # decides, so a card renamed to it later doesn't take it over
        wanted = same_name_key(label)
        first = db.query(Charge.payment_type, Charge.name).order_by(Charge.id)
        used = next((key for key, other in first if same_name_key(other) == wanted), None)
        found = used and db.query(PaymentType).filter_by(key=used).first()
    if found:
        if active and not found.is_active:
            old = payment_type_values(found)
            found.is_active = True
            AuditLogger.log_update(db, "payment_type", found.id, old, payment_type_values(found))
        return found.key
    base = re.sub(r"[^a-z0-9]+", "_", label.lower()).strip("_")[:27] or "payment"
    taken = {r[0] for r in db.query(PaymentType.key)}
    key = base if base not in taken else next(f"{base}_{n}" for n in count(2) if f"{base}_{n}" not in taken)
    added = PaymentType(key=key, label=label, is_active=active)
    db.add(added)
    db.flush()
    AuditLogger.log_create(db, "payment_type", added.id, payment_type_values(added))
    return key


def _values(charge: Charge) -> dict:
    return {k: getattr(charge, k) for k in ("name", "amount", "payment_type", "term_id", "class_code", "student_id")}


def add_charge(db: Session, **fields) -> Charge:
    """Adds and audits without committing."""
    active = fields.pop("active", True)
    if fields.get("payment_type"):
        require_payment_type(db, fields["payment_type"])
    else:
        fields["payment_type"] = type_for_name(db, fields["name"], active)
    charge = Charge(**fields)
    db.add(charge)
    db.flush()
    AuditLogger.log_create(db, "charge", charge.id, _values(charge))
    return charge


def _recorded_against(db: Session, charge_ids: list[int]) -> set[int]:
    """Which of these had money recorded directly against them."""
    rows = db.query(StudentPayment.charge_id).filter(StudentPayment.charge_id.in_(charge_ids))
    return {r[0] for r in rows}


def delete_unpaid(db: Session, charge: Charge) -> None:
    """Deletes without committing; refuses once money was recorded against it.
    Money that only spilled onto it, or was bank-matched, reflows to other fees."""
    if _recorded_against(db, [charge.id]):
        raise HTTPException(400, f"Money has been recorded against '{charge.name}', so it can't be deleted")
    # a discount names its fees by id: deleting one would silently end it
    ticked = db.query(Enrollment.discount_charge_ids).filter(Enrollment.discount_charge_ids.isnot(None))
    discounted = sum(charge.id in json.loads(ids) for (ids,) in ticked)
    if discounted:
        raise HTTPException(400, f"{discounted} student(s) have a discount on '{charge.name}'. Remove the discount "
                                 "first, or edit the amount on the Payments page instead.")
    AuditLogger.log_delete(db, "charge", charge.id, _values(charge))
    db.delete(charge)


def _to_out(db: Session, charges: list[Charge], term_id: int) -> list[ChargeOut]:
    ledger = term_ledger(db, term_id)
    class_names = {c.code: c.name for c in db.query(Class).all()}
    student_names = dict(db.query(Student.id, Student.name).all())
    rows = [row for entry in ledger.values() for row in entry["charges"]]
    recorded = _recorded_against(db, [c.id for c in charges])
    out = []
    for charge in charges:
        paid = [amount for c, amount in rows if c.id == charge.id]
        out.append(ChargeOut(
            id=charge.id, name=charge.name, amount=charge.amount, payment_type=charge.payment_type,
            term_id=charge.term_id, class_code=charge.class_code, student_id=charge.student_id,
            target_name=(class_names.get(charge.class_code, charge.class_code) if charge.class_code
                         else student_names.get(charge.student_id, "Unknown student")),
            student_count=len(paid), collected=round(sum(paid), 2), removable=charge.id not in recorded,
            expected=round(sum(e["due"].get(charge.id, 0) for e in ledger.values()), 2),
        ))
    return out


@router.get("/", response_model=list[ChargeOut])
def list_charges(term_id: int, db: Session = Depends(get_db)):
    charges = db.query(Charge).filter(Charge.term_id == term_id).order_by(Charge.id.desc()).all()
    return _to_out(db, charges, term_id)


@router.post("/", response_model=ChargeOut, status_code=201)
def create_charge(body: ChargeIn, db: Session = Depends(get_db)):
    if not db.get(Term, body.term_id):
        raise HTTPException(404, "Term not found")
    if body.class_code is not None:
        if not db.query(Class).filter(Class.code == body.class_code, Class.is_active.is_(True)).first():
            raise HTTPException(400, f"Unknown class code '{body.class_code}'")
    else:
        student = db.get(Student, body.student_id)
        if not student:
            raise HTTPException(404, "Student not found")
        enrolled = db.query(Enrollment).filter(
            Enrollment.student_id == body.student_id, Enrollment.term_id == body.term_id,
        ).first()
        if not enrolled:
            raise HTTPException(400, f"Enroll {student.name} in a class for this term first")

    charge = add_charge(db, **body.model_dump())
    db.commit()
    db.refresh(charge)
    return _to_out(db, [charge], charge.term_id)[0]


@router.patch("/{charge_id}", response_model=ChargeOut)
def update_charge(charge_id: int, body: ChargeUpdate, db: Session = Depends(get_db)):
    charge = db.get(Charge, charge_id)
    if not charge:
        raise HTTPException(404, "Payment not found")
    old = _values(charge)
    charge.name = body.name
    charge.amount = body.amount
    if _values(charge) != old:
        AuditLogger.log_update(db, "charge", charge.id, old, _values(charge))
    db.commit()
    db.refresh(charge)
    return _to_out(db, [charge], charge.term_id)[0]


@router.delete("/{charge_id}", status_code=204)
def delete_charge(charge_id: int, db: Session = Depends(get_db)):
    charge = db.get(Charge, charge_id)
    if not charge:
        raise HTTPException(404, "Payment not found")
    delete_unpaid(db, charge)
    db.commit()
