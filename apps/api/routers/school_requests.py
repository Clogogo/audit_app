"""New-school requests, reviewed by the application owner only."""
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session

from database import get_db
from models import SchoolDecision, User
from utils import school_registration
from utils.auth import require_platform_admin

router = APIRouter(
    prefix="/platform/school-requests",
    tags=["school requests"],
    dependencies=[Depends(require_platform_admin)],
)


class SchoolRequestOut(BaseModel):
    id: int
    name: str
    requested_at: datetime | None
    registrant_email: str | None
    registrant_name: str | None
    email_verified: bool


class SchoolDecisionOut(BaseModel):
    id: int
    school_name: str
    registrant_email: str | None
    decision: str
    decided_by: str
    decided_at: datetime


def _decide(action, db: Session, school_id: int, owner: User):
    try:
        return action(db, school_id, owner.email)
    except school_registration.RegistrationError as error:
        raise HTTPException(status_code=error.status_code, detail=error.message)


@router.get("", response_model=list[SchoolRequestOut])
def list_school_requests(db: Session = Depends(get_db)):
    return school_registration.list_pending(db)


@router.get("/decisions", response_model=list[SchoolDecisionOut])
def list_school_decisions(db: Session = Depends(get_db)):
    return db.query(SchoolDecision).order_by(SchoolDecision.id.desc()).all()


@router.post("/{school_id}/approve")
def approve_school_request(
    school_id: int, db: Session = Depends(get_db), owner: User = Depends(require_platform_admin),
):
    name, email = _decide(school_registration.approve, db, school_id, owner)
    return {"message": f"Approved {name}; {email} is now its administrator."}


@router.post("/{school_id}/reject")
def reject_school_request(
    school_id: int, db: Session = Depends(get_db), owner: User = Depends(require_platform_admin),
):
    _decide(school_registration.reject, db, school_id, owner)
    return {"message": "Request rejected; the school name is available again."}
