"""
Classes — CRUD-managed grade levels. `code` is what Enrollment.class_code and
the payment-reference format embed, so it can only change while nothing uses it. What
a class owes is a set of Charges (see charges.py), which can be added or
removed while saving the class.

Reuses the "transactions" permission, same as students.py — this is part
of the same student payment-attribution feature area.
"""
from datetime import datetime
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from database import get_db
from models import Charge, Class, Family, Staff, Term
from routers.charges import add_charge, NewCharge, delete_unpaid
from utils.audit import AuditLogger
from utils.auth import require_permission
from utils.student_codes import CLASS_CODE, class_codes_in_use

router = APIRouter(prefix="/classes", tags=["classes"], dependencies=[Depends(require_permission("transactions"))])


class ClassUpdate(BaseModel):
    name: str
    code: Optional[str] = Field(None, pattern=CLASS_CODE)  # left unchanged if not sent
    is_active: bool = True
    teacher_id: Optional[int] = None     # staff.id; left unchanged if not sent
    term_id: Optional[int] = None        # the term add_charges belong to
    add_charges: list[NewCharge] = []
    remove_charge_ids: list[int] = []


class ClassIn(ClassUpdate):
    code: str = Field(pattern=CLASS_CODE)  # anything else can't be read back out of a payment reference


class ClassOut(BaseModel):
    id: int
    code: str
    name: str
    is_active: bool
    teacher_id: Optional[int]
    teacher_name: Optional[str]
    created_at: datetime
    code_locked: bool = False  # students, payments or bank records use it

    class Config:
        from_attributes = True


@router.get("/", response_model=list[ClassOut])
def list_classes(db: Session = Depends(get_db)):
    used = class_codes_in_use(db)
    classes = db.query(Class).order_by(Class.id).all()  # seed order is school order
    for klass in classes:
        klass.code_locked = klass.code in used
    return classes


class TeacherOut(BaseModel):
    """Names only — the staff directory also holds pay and bank details."""
    id: int
    full_name: str
    role: Optional[str]

    class Config:
        from_attributes = True


def _set_teacher(db: Session, klass: Class, teacher_id: Optional[int]) -> None:
    if teacher_id is not None and teacher_id != klass.teacher_id:
        member = db.get(Staff, teacher_id)
        if not member or not member.is_active:
            raise HTTPException(400, "Choose an active staff member as the class teacher")
    klass.teacher_id = teacher_id


@router.get("/teachers", response_model=list[TeacherOut])
def list_teachers(db: Session = Depends(get_db)):
    return db.query(Staff).filter(Staff.is_active.is_(True)).order_by(Staff.full_name).all()


def _class_values(klass: Class) -> dict:
    return {k: getattr(klass, k) for k in ("code", "name", "is_active", "teacher_id")}


def _change_code(db: Session, klass: Class, code: str) -> None:
    used = class_codes_in_use(db)
    if klass.code in used:
        raise HTTPException(400, f"'{klass.code}' is used by students, payments or bank records, so it cannot change")
    if code in used:
        raise HTTPException(400, f"'{code}' is used by existing records. Choose another code.")
    if db.query(Family).filter(Family.prefix == code).first():
        raise HTTPException(400, f"'{code}' is used in a family's payment code. Choose another code.")
    if db.query(Class).filter(Class.code == code).first():
        raise HTTPException(400, f"Class code '{code}' already exists")
    klass.code = code
    db.flush()  # the charges added with this save look the class up by its code


def _apply_charges(db: Session, klass: Class, body: ClassUpdate) -> None:
    """Stages the class's payment changes; the caller commits them together
    with the class itself, so a rejected one saves nothing."""
    for charge_id in body.remove_charge_ids:
        charge = db.get(Charge, charge_id)
        if not charge or charge.class_code != klass.code:
            raise HTTPException(400, "That payment does not belong to this class")
        delete_unpaid(db, charge)
    if not body.add_charges:
        return
    if not klass.is_active:
        raise HTTPException(400, "Activate the class before adding payments to it")
    if body.term_id is None or not db.get(Term, body.term_id):
        raise HTTPException(400, "Choose a term for the class payments")
    for charge in body.add_charges:
        add_charge(db, **charge.model_dump(), term_id=body.term_id, class_code=klass.code)


@router.post("/", response_model=ClassOut, status_code=201)
def create_class(body: ClassIn, db: Session = Depends(get_db)):
    if db.query(Family).filter(Family.prefix == body.code).first():
        raise HTTPException(400, f"'{body.code}' is used in a family's payment code. Choose another code.")
    klass = Class(code=body.code, name=body.name, is_active=body.is_active)
    _set_teacher(db, klass, body.teacher_id)
    db.add(klass)
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        raise HTTPException(400, f"Class code '{body.code}' already exists")
    AuditLogger.log_create(db, "class", klass.id, _class_values(klass))
    _apply_charges(db, klass, body)
    db.commit()
    db.refresh(klass)
    return klass


@router.patch("/{class_id}", response_model=ClassOut)
def update_class(class_id: int, body: ClassUpdate, db: Session = Depends(get_db)):
    klass = db.get(Class, class_id)
    if not klass:
        raise HTTPException(404, "Class not found")
    old = _class_values(klass)
    if body.code and body.code != klass.code:
        _change_code(db, klass, body.code)
    klass.name = body.name
    klass.is_active = body.is_active
    if "teacher_id" in body.model_fields_set:
        _set_teacher(db, klass, body.teacher_id)
    if _class_values(klass) != old:
        AuditLogger.log_update(db, "class", klass.id, old, _class_values(klass))
    _apply_charges(db, klass, body)
    db.commit()
    db.refresh(klass)
    klass.code_locked = klass.code in class_codes_in_use(db)
    return klass
