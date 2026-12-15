"""Library — school textbooks and which teacher holds them."""
from datetime import date
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import func
from sqlalchemy.orm import Session

from database import get_db
from models import BookLoan, Class, LibraryBook, Staff
from utils.audit import AuditLogger
from utils.auth import require_permission
from utils.errors import get_or_404

router = APIRouter(prefix="/library", tags=["library"], dependencies=[Depends(require_permission("inventory"))])


class BookIn(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    title: str = Field(min_length=1, max_length=200)
    subject: Optional[str] = Field(None, max_length=100)
    class_level: Optional[str] = Field(None, max_length=50)
    copies: int = Field(ge=0, le=10000)


class BookOut(BookIn):
    id: int
    on_loan: int
    available: int


class LoanIn(BaseModel):
    book_id: int
    staff_id: int
    quantity: int = Field(1, ge=1)
    issued_on: Optional[date] = None


class LoanOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    book_id: int
    book_title: str
    teacher_name: str
    quantity: int
    issued_on: date
    returned_on: Optional[date]


class TeacherOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    full_name: str


def _on_loan(db: Session) -> dict[int, int]:
    """Copies currently out, per book."""
    rows = (
        db.query(BookLoan.book_id, func.sum(BookLoan.quantity))
        .filter(BookLoan.returned_on.is_(None))
        .group_by(BookLoan.book_id)
    )
    return {book_id: int(total) for book_id, total in rows}


def _book_out(book: LibraryBook, out: int) -> BookOut:
    return BookOut(
        id=book.id, title=book.title, subject=book.subject, class_level=book.class_level,
        copies=book.copies, on_loan=out, available=book.copies - out,
    )


def _locked_book(db: Session, book_id: int) -> LibraryBook:
    """Row lock, so two requests at once cannot both take the last copy."""
    book = db.query(LibraryBook).filter(LibraryBook.id == book_id).with_for_update().first()
    if not book:
        raise HTTPException(404, "Book not found")
    return book


@router.get("/books", response_model=list[BookOut])
def list_books(db: Session = Depends(get_db)):
    out = _on_loan(db)
    books = db.query(LibraryBook).order_by(LibraryBook.title, LibraryBook.id)
    return [_book_out(b, out.get(b.id, 0)) for b in books]


@router.post("/books", response_model=BookOut, status_code=201)
def add_book(data: BookIn, db: Session = Depends(get_db)):
    book = LibraryBook(**data.model_dump())
    db.add(book)
    db.flush()
    AuditLogger.log_action(db, "library_book", book.id, "create", new_values=data.model_dump())
    db.commit()
    return _book_out(book, 0)


@router.put("/books/{book_id}", response_model=BookOut)
def update_book(book_id: int, data: BookIn, db: Session = Depends(get_db)):
    book = _locked_book(db, book_id)
    out = _on_loan(db).get(book.id, 0)
    if data.copies < out:
        raise HTTPException(409, f"{out} are with teachers, so there cannot be fewer copies than that")
    old = {key: getattr(book, key) for key in data.model_dump()}
    for key, value in data.model_dump().items():
        setattr(book, key, value)
    AuditLogger.log_action(db, "library_book", book.id, "update", old_values=old, new_values=data.model_dump())
    db.commit()
    return _book_out(book, out)


@router.delete("/books/{book_id}", status_code=204)
def delete_book(book_id: int, db: Session = Depends(get_db)):
    book = _locked_book(db, book_id)
    if db.query(BookLoan.id).filter(BookLoan.book_id == book.id).first():
        raise HTTPException(409, "This book has loan records, so it cannot be deleted. Set its copies to 0 instead.")
    AuditLogger.log_action(db, "library_book", book.id, "delete", old_values={"title": book.title})
    db.delete(book)
    db.commit()


@router.get("/loans", response_model=list[LoanOut])
def list_loans(open_only: bool = False, db: Session = Depends(get_db)):
    q = db.query(BookLoan)
    if open_only:
        q = q.filter(BookLoan.returned_on.is_(None))
    return q.order_by(BookLoan.issued_on.desc(), BookLoan.id.desc()).all()


@router.post("/loans", response_model=LoanOut, status_code=201)
def issue_book(data: LoanIn, db: Session = Depends(get_db)):
    book = _locked_book(db, data.book_id)
    teacher = get_or_404(db, Staff, data.staff_id, "Teacher")
    available = book.copies - _on_loan(db).get(book.id, 0)
    if data.quantity > available:
        noun = "copy is" if available == 1 else "copies are"
        raise HTTPException(409, f"Only {available} {noun} available")
    loan = BookLoan(
        book_id=book.id, staff_id=teacher.id, teacher_name=teacher.full_name,
        quantity=data.quantity, issued_on=data.issued_on or date.today(),
    )
    db.add(loan)
    db.flush()
    AuditLogger.log_action(
        db, "library_loan", loan.id, "issue",
        new_values={"book": book.title, "teacher": teacher.full_name, "quantity": loan.quantity},
    )
    db.commit()
    return loan


@router.post("/loans/{loan_id}/return", response_model=LoanOut)
def return_book(loan_id: int, db: Session = Depends(get_db)):
    loan = db.query(BookLoan).filter(BookLoan.id == loan_id).with_for_update().first()
    if not loan:
        raise HTTPException(404, "Loan not found")
    if loan.returned_on:
        raise HTTPException(409, "These books were already returned")
    loan.returned_on = date.today()
    AuditLogger.log_action(db, "library_loan", loan.id, "return", new_values={"returned_on": str(loan.returned_on)})
    db.commit()
    return loan


@router.get("/teachers", response_model=list[TeacherOut])
def list_teachers(db: Session = Depends(get_db)):
    """Names only: the staff directory itself also holds pay and bank details."""
    return db.query(Staff).filter(Staff.is_active.is_(True)).order_by(Staff.full_name).all()


@router.get("/classes", response_model=list[str])
def list_class_names(db: Session = Depends(get_db)):
    """Here because /classes needs the transactions permission, which librarians may not have."""
    active = db.query(Class.name).filter(Class.is_active.is_(True)).order_by(Class.id)  # school order
    return [name for (name,) in active]
