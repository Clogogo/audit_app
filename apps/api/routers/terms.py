"""Terms — named custom date ranges (e.g. school terms) reusable as a filter across pages."""
from datetime import date, datetime

from fastapi import APIRouter, Depends, HTTPException
from utils.auth import require_permission
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from database import get_db
from models import Charge, Enrollment, Term
from utils.terms import accounting_period, closes_on, neighbours

router = APIRouter(prefix="/terms", tags=["terms"])

# Enrollment screens need the term list; only staff managers may change it.
_can_read = [Depends(require_permission("staff", "transactions"))]
_can_write = [Depends(require_permission("staff"))]


class TermIn(BaseModel):
    name: str
    start_date: date
    end_date: date
    closing_date: date | None = None
    # a mistyped year would be locked once students are enrolled, and their codes never match
    term_number: int | None = Field(None, ge=1, le=3)
    academic_year: int | None = Field(None, ge=2000, le=2099)


class TermOut(BaseModel):
    id: int
    name: str
    start_date: date
    end_date: date
    closing_date: date | None
    period_start: date  # the dates whose money counts for this term
    period_end: date
    term_number: int | None
    academic_year: int | None
    created_at: datetime

    class Config:
        from_attributes = True


def _require_unique_number(db: Session, year: int | None, number: int | None, term_id: int | None = None) -> None:
    """Two terms with the same year and number would share payment references."""
    if year is None or number is None:
        return
    clash = db.query(Term).filter(Term.academic_year == year, Term.term_number == number, Term.id != term_id).first()
    if clash:
        raise HTTPException(400, f"'{clash.name}' already uses that academic year and term number")


def _require_closing_order(
    db: Session, start: date, end: date, closing: date | None, term_id: int | None = None,
) -> None:
    if closing is None:
        return
    if closing < start:
        raise HTTPException(422, "Closing date must be on or after the start date")
    previous, following = neighbours(db, start, term_id)
    # Overlapping ranges (a whole-year "term") have no order to keep.
    if previous and previous.end_date < start and closing <= closes_on(previous):
        raise HTTPException(422, f"Closing date must be after '{previous.name}' closes ({closes_on(previous)})")
    if following and following.start_date > end and closing >= closes_on(following):
        raise HTTPException(422, f"Closing date must be before '{following.name}' closes ({closes_on(following)})")


def _out(db: Session, term: Term) -> TermOut:
    start, end = accounting_period(db, term)
    stored = {name: getattr(term, name) for name in TermOut.model_fields if not name.startswith("period_")}
    return TermOut(**stored, period_start=start, period_end=end)


def _has_enrollments(db: Session, term_id: int) -> bool:
    return db.query(Enrollment.id).filter(Enrollment.term_id == term_id).first() is not None


@router.get("/", response_model=list[TermOut], dependencies=_can_read)
def list_terms(db: Session = Depends(get_db)):
    return [_out(db, t) for t in db.query(Term).order_by(Term.start_date.desc()).all()]


@router.post("/", response_model=TermOut, status_code=201, dependencies=_can_write)
def create_term(body: TermIn, db: Session = Depends(get_db)):
    if body.end_date < body.start_date:
        raise HTTPException(422, "End date must be on or after the start date")
    _require_unique_number(db, body.academic_year, body.term_number)
    _require_closing_order(db, body.start_date, body.end_date, body.closing_date)
    term = Term(**body.model_dump())
    db.add(term)
    db.commit()
    db.refresh(term)
    return _out(db, term)


@router.put("/{term_id}", response_model=TermOut, dependencies=_can_write)
def update_term(term_id: int, body: TermIn, db: Session = Depends(get_db)):
    term = db.get(Term, term_id)
    if not term:
        raise HTTPException(404, "Term not found")
    if body.end_date < body.start_date:
        raise HTTPException(422, "End date must be on or after the start date")
    changes = body.model_dump(exclude_unset=True)
    _require_closing_order(
        db, body.start_date, body.end_date, changes.get("closing_date", term.closing_date), term_id,
    )
    identity = {k: changes.get(k, getattr(term, k)) for k in ("academic_year", "term_number")}
    if any(identity[k] != getattr(term, k) for k in identity):
        if _has_enrollments(db, term_id):
            raise HTTPException(400, "Students are enrolled in this term, so its academic year and term number "
                                     "can't change (parents already have their payment references)")
        _require_unique_number(db, identity["academic_year"], identity["term_number"], term_id)
    for k, v in changes.items():
        setattr(term, k, v)
    db.commit()
    db.refresh(term)
    return _out(db, term)


@router.delete("/{term_id}", status_code=204, dependencies=_can_write)
def delete_term(term_id: int, db: Session = Depends(get_db)):
    term = db.get(Term, term_id)
    if not term:
        raise HTTPException(404, "Term not found")
    if _has_enrollments(db, term_id) or db.query(Charge.id).filter(Charge.term_id == term_id).first():
        raise HTTPException(400, "This term has students or payments recorded against it, so it can't be deleted")
    db.delete(term)
    db.commit()
