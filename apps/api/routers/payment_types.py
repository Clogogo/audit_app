"""
Payment Types — CRUD-managed categories (school fee, lesson fee, party
money, book money, ...). Amounts live on each Charge, not here. `key` is
what Charge/StudentPayment.payment_type stores; immutable after creation.

Reuses the "transactions" permission, same as students.py/classes.py.
"""
from collections import defaultdict
from datetime import datetime
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from database import get_db
from models import Charge, PaymentType
from routers.charges import find_type_named
from utils.audit import AuditLogger, payment_type_values
from utils.auth import require_permission
from utils.student_codes import same_name_key

router = APIRouter(prefix="/payment-types", tags=["payment-types"], dependencies=[Depends(require_permission("transactions"))])


class PaymentTypeUpdate(BaseModel):
    model_config = {"str_strip_whitespace": True}
    # a blank name would be read into almost every bank narration
    label: str = Field(min_length=1, max_length=100)
    is_active: bool = True


class PaymentTypeIn(PaymentTypeUpdate):
    key: str = Field(min_length=1, max_length=30)


class PaymentTypeOut(BaseModel):
    id: int
    key: str
    label: str
    is_active: bool
    created_at: datetime
    used_names: list[str] = []  # what payments of this type are called

    class Config:
        from_attributes = True


def _require_new_name(db: Session, label: str, own_id: Optional[int] = None) -> None:
    clash = find_type_named(db, label)
    if clash and clash.id != own_id:
        raise HTTPException(400, f"'{clash.label}' already uses that name")


@router.get("/", response_model=list[PaymentTypeOut])
def list_payment_types(db: Session = Depends(get_db)):
    used: dict[str, set[str]] = defaultdict(set)
    for key, name in db.query(Charge.payment_type, Charge.name).distinct():
        used[key].add(name)
    return [
        PaymentTypeOut.model_validate(t).model_copy(update={"used_names": sorted(used[t.key])})
        for t in db.query(PaymentType).order_by(PaymentType.key)
    ]


@router.post("/", response_model=PaymentTypeOut, status_code=201)
def create_payment_type(body: PaymentTypeIn, db: Session = Depends(get_db)):
    _require_new_name(db, body.label)
    payment_type = PaymentType(**body.model_dump())
    db.add(payment_type)
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        raise HTTPException(400, f"Payment type key '{body.key}' already exists")
    AuditLogger.log_create(db, "payment_type", payment_type.id, payment_type_values(payment_type))
    db.commit()
    db.refresh(payment_type)
    return payment_type


@router.patch("/{payment_type_id}", response_model=PaymentTypeOut)
def update_payment_type(payment_type_id: int, body: PaymentTypeUpdate, db: Session = Depends(get_db)):
    payment_type = db.get(PaymentType, payment_type_id)
    if not payment_type:
        raise HTTPException(404, "Payment type not found")
    # only a rename can create a clash: names that already clash must still be switchable off
    if same_name_key(body.label) != same_name_key(payment_type.label):
        _require_new_name(db, body.label, payment_type_id)
    old = payment_type_values(payment_type)
    for key, value in body.model_dump().items():
        setattr(payment_type, key, value)
    if payment_type_values(payment_type) != old:
        AuditLogger.log_update(db, "payment_type", payment_type.id, old, payment_type_values(payment_type))
    db.commit()
    db.refresh(payment_type)
    return payment_type
