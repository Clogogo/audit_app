"""Students stay on the roll from one term to the next within a school year,
keeping their class and number, until they are deactivated. A new school year
is left empty: moving children up a class is the school's decision."""
from datetime import date

from sqlalchemy.orm import Session

from models import Enrollment, Student, StudentPayment, Term
from utils.audit import AuditLogger
from utils.student_codes import next_serial_number
from utils.terms import closes_on


def carry_over(db: Session, term: Term) -> None:
    """Enrols into `term` every active student who was in an earlier term of the
    same school year and isn't in this one. A term that has ended is left as it
    was, so nobody is billed for one they weren't in. Does not commit."""
    if not term.term_number or not term.academic_year or closes_on(term) < date.today():
        return
    db.flush()
    enrolled = {row[0] for row in db.query(Enrollment.student_id).filter(Enrollment.term_id == term.id)}
    earlier = (
        db.query(Enrollment)
        .join(Term, Term.id == Enrollment.term_id)
        .join(Student, Student.id == Enrollment.student_id)
        .filter(Term.academic_year == term.academic_year, Term.term_number < term.term_number,
                Student.is_active.is_(True))
        .order_by(Term.term_number.desc(), Enrollment.class_code, Enrollment.serial_number)
    )
    taken = {tuple(row) for row in db.query(Enrollment.class_code, Enrollment.serial_number).filter(
        Enrollment.term_id == term.id)}
    for previous in earlier.all():
        if previous.student_id in enrolled:
            continue
        serial = previous.serial_number
        if (previous.class_code, serial) in taken:
            serial = next_serial_number(db, academic_year=term.academic_year, class_code=previous.class_code)
        added = Enrollment(student_id=previous.student_id, term_id=term.id,
                           class_code=previous.class_code, serial_number=serial)
        db.add(added)
        db.flush()
        AuditLogger.log_create(db, "enrollment", added.id, {
            "student_id": added.student_id, "term_id": term.id,
            "class_code": added.class_code, "serial_number": serial,
        })
        enrolled.add(added.student_id)
        taken.add((added.class_code, serial))


def carry_over_all(db: Session) -> None:
    """Brings every term up to date, oldest first. Does not commit."""
    for term in db.query(Term).order_by(Term.academic_year, Term.term_number).all():
        carry_over(db, term)


def withdraw_from_coming_terms(db: Session, student: Student, after: Term | None = None) -> None:
    """Takes a student off terms yet to start, unless money or a discount is
    already recorded there; with `after`, only off later terms of that school
    year. Does not commit."""
    coming = (
        db.query(Enrollment).join(Term, Term.id == Enrollment.term_id)
        .filter(Enrollment.student_id == student.id, Term.start_date > date.today(),
                Enrollment.discount_type.is_(None),
                Enrollment.id.notin_(db.query(StudentPayment.enrollment_id)))
    )
    if after:
        coming = coming.filter(Term.academic_year == after.academic_year, Term.term_number > after.term_number)
    for enrollment in coming.all():
        _remove(db, enrollment)


def release_students(db: Session, term: Term) -> bool:
    """Empties a term so it can be deleted or renumbered. Refuses, changing
    nothing, once it has started or anything is recorded on one of its places.
    Does not commit."""
    enrollments = db.query(Enrollment).filter(Enrollment.term_id == term.id).all()
    if enrollments and (term.start_date <= date.today()
                        or any(e.discount_type or e.payments for e in enrollments)):
        return False
    for enrollment in enrollments:
        _remove(db, enrollment)
    db.flush()
    return True


def _remove(db: Session, enrollment: Enrollment) -> None:
    AuditLogger.log_delete(db, "enrollment", enrollment.id, {
        "student_id": enrollment.student_id, "term_id": enrollment.term_id,
        "class_code": enrollment.class_code, "serial_number": enrollment.serial_number,
    })
    db.delete(enrollment)
