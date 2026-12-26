"""Which dates' money belongs to a term."""
from datetime import date, timedelta

from sqlalchemy.orm import Session

from models import Term


def closes_on(term: Term) -> date:
    return term.closing_date or term.end_date


def neighbours(db: Session, start_date: date, term_id: int | None) -> tuple[Term | None, Term | None]:
    """The terms starting just before and just after a term starting on start_date."""
    others = db.query(Term).filter(Term.id != (term_id or 0)).order_by(Term.start_date, Term.id).all()
    before = [t for t in others if t.start_date < start_date]
    after = [t for t in others if t.start_date > start_date]
    return (before[-1] if before else None), (after[0] if after else None)


def accounting_period(db: Session, term: Term) -> tuple[date, date]:
    """From the day after the previous term closed to the day this one closes, both included."""
    end = closes_on(term)
    previous, _ = neighbours(db, term.start_date, term.id)
    # A range that overlaps the previous one (a whole-year "term") keeps its own start.
    if previous is None or closes_on(previous) >= end:
        return term.start_date, end
    return closes_on(previous) + timedelta(days=1), end
