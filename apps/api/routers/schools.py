"""School context and membership endpoints."""
import re

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session
from sqlalchemy.exc import IntegrityError

from database import get_db, seed_new_school
from models import School, SchoolMembership, User
from utils.auth import get_authenticated_user, require_platform_admin
from utils.school_names import clean_school_name, normalize_school_name

router = APIRouter(prefix="/schools", tags=["schools"])


class SchoolOut(BaseModel):
    id: int
    name: str
    role: str


class SchoolCreate(BaseModel):
    name: str = Field(min_length=2, max_length=200)


@router.get("/mine", response_model=list[SchoolOut])
def my_schools(user: User = Depends(get_authenticated_user), db: Session = Depends(get_db)):
    db.info["school_id"] = None
    memberships = db.query(SchoolMembership).filter(
        SchoolMembership.user_id == user.id,
        SchoolMembership.is_active.is_(True),
    ).all()
    result = []
    for membership in memberships:
        school = db.get(School, membership.school_id)
        if school and school.is_active:
            db.info["school_id"] = school.id
            result.append(SchoolOut(id=school.id, name=school.name, role=membership.role.name))
    return result


@router.post("", response_model=SchoolOut, status_code=201)
def create_school(
    data: SchoolCreate,
    user: User = Depends(require_platform_admin),
    db: Session = Depends(get_db),
):
    """Create a tenant directly only through application-owner approval."""
    name = clean_school_name(data.name)
    if len(name) < 2:
        raise HTTPException(status_code=422, detail="School name must contain at least two characters")
    normalized_name = normalize_school_name(name)
    existing_name = db.query(School.id).filter(School.normalized_name == normalized_name).first()
    if existing_name:
        raise HTTPException(status_code=409, detail="A school with this name is already registered.")
    base_slug = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-") or "school"
    slug = base_slug
    suffix = 2
    while db.query(School.id).filter(School.slug == slug).first():
        slug = f"{base_slug}-{suffix}"
        suffix += 1
    school = School(name=name, normalized_name=normalized_name, slug=slug)
    db.add(school)
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="A school with this name is already registered.")

    # Each school gets its own role rows so a local administrator cannot
    # change another school's permission set.
    db.info["school_id"] = school.id
    role = seed_new_school(db)["Admin"]
    membership = SchoolMembership(school_id=school.id, user_id=user.id, role_id=role.id)
    db.add(membership)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="A school with this name is already registered.")
    return SchoolOut(id=school.id, name=school.name, role=role.name)
