"""Payment-reference code generation and parsing for student fee matching.

Format: MLS/{class_code}/{yy}-{term_number}{serial:02d}, e.g. MLS/N1/26-126
means Nursery 1, 2026/2027 academic year, term 1, student serial 26 for
that class+year. The year is encoded directly so the code alone (no
transaction date needed) uniquely identifies the Enrollment — serials
reset each academic year, so without it the same code would recur every
year for a different student. The code is tied to an Enrollment
(class+term), not permanently to a Student, since it changes every term as
students are promoted.

Classes are CRUD-managed (see models.Class), not hardcoded here, so the
class-code segment is matched generically rather than against a fixed
list — whether a code belongs to a real class is checked where it matters
(enrollment creation, resolving against real Enrollments), not at parse time.
"""
import re

from sqlalchemy import func
from sqlalchemy.orm import Session

from models import BankTransaction, Charge, Class, Enrollment, Family, Term, Transaction

_PAYMENT_TYPE_KEYWORDS = {
    "lesson_fee": ("lesson", "lecture"),
    "party_money": ("party",),
    "book_money": ("book",),
}

_VALID_TERM_DIGITS = {"1", "2", "3"}

_CLASS = r"[A-Z][A-Z0-9]{0,3}"
CLASS_CODE = rf"^{_CLASS}$"
_CODE_PATTERN = re.compile(rf"MLS/({_CLASS})/(\d{{2}})-(\d)(\d+)")


def next_serial_number(db: Session, academic_year: int, class_code: str) -> int:
    """The next available serial number for a class within an academic
    year — one past the highest serial already assigned to that class
    across any of the year's terms, or 1 if none yet. The pool is shared
    across term 1/2/3 of the same year rather than resetting each term, so
    returning students in the same class keep a predictable position."""
    highest = (
        db.query(func.max(Enrollment.serial_number))
        .join(Term, Enrollment.term_id == Term.id)
        .filter(Term.academic_year == academic_year, Enrollment.class_code == class_code)
        .scalar()
    )
    return (highest or 0) + 1


def generate_payment_reference(class_code: str, academic_year: int, term_number: int, serial_number: int) -> str:
    return f"MLS/{class_code}/{academic_year % 100:02d}-{term_number}{serial_number:02d}"


def parse_payment_reference(text: str) -> tuple[str, int, int, int] | None:
    """Extract (class_code, academic_year, term_number, serial_number) from
    a bank description that contains a payment-reference code, or None if
    no recognizable code is present. Searches rather than anchors, since a
    real bank narration is never just the bare code. academic_year is
    reconstructed as a full year (20xx) from the code's 2-digit year."""
    match = _CODE_PATTERN.search(text or "")
    if not match:
        return None
    class_code, year_digits, term_digit, serial_digits = match.groups()
    if term_digit not in _VALID_TERM_DIGITS:
        return None
    return class_code, 2000 + int(year_digits), int(term_digit), int(serial_digits)


def class_codes_in_use(db: Session) -> set[str]:
    """Codes that students, payments or bank narrations already refer to."""
    used = {code for (code,) in db.query(Enrollment.class_code).distinct()}
    used |= {code for (code,) in db.query(Charge.class_code).filter(Charge.class_code.isnot(None)).distinct()}
    for model in (Transaction, BankTransaction):
        for (text,) in db.query(model.description).filter(model.description.ilike("%MLS/%")):
            used |= {match[0] for match in _CODE_PATTERN.findall(text.upper())}
    return used


def _singular(word: str) -> str:
    return word[:-1] if len(word) > 3 and word.endswith("s") else word


def same_name_key(label: str) -> str:
    """Payment names that differ only by capitals, spacing or a plural are one name."""
    return " ".join(_singular(w) for w in label.casefold().split())


def detect_payment_type(text: str, labels: dict[str, str] | None = None) -> str:
    """Guess the fee type from a bank description: a fee type named in it
    ({key: label}), then keywords, defaulting to school_fee."""
    lowered = (text or "").lower()
    for key, label in sorted((labels or {}).items(), key=lambda item: -len(item[1])):
        words = same_name_key(label).split()
        pattern = r"\s+".join(re.escape(w) + "s?" for w in words)  # "school fees" names "School Fee"
        if words and re.search(rf"(?<!\w){pattern}(?!\w)", lowered):
            return key
    for payment_type, keywords in _PAYMENT_TYPE_KEYWORDS.items():
        if any(keyword in lowered for keyword in keywords):
            return payment_type
    return "school_fee"


def resolve_code(db: Session, text: str) -> tuple[Enrollment | None, int | None]:
    """(enrollment, family_id) a bank description's payment code refers to. The
    code encodes academic_year + term_number + class_code + serial_number. A
    family's code has its letters where the class goes; its enrollment is the
    first member enrolled that term, and family_id is set."""
    parsed = parse_payment_reference(text)
    if not parsed:
        return None, None
    class_code, academic_year, term_number, serial_number = parsed
    terms = db.query(Enrollment).join(Term, Enrollment.term_id == Term.id).filter(
        Term.academic_year == academic_year, Term.term_number == term_number,
    )
    if db.query(Class).filter(Class.code == class_code).first():
        return terms.filter(
            Enrollment.class_code == class_code, Enrollment.serial_number == serial_number,
        ).first(), None
    family = db.query(Family).filter(Family.id == serial_number, Family.prefix == class_code).first()
    if not family:
        # enrollments can outlive their class record
        return terms.filter(
            Enrollment.class_code == class_code, Enrollment.serial_number == serial_number,
        ).first(), None
    for member in family.members:
        enrollment = terms.filter(Enrollment.student_id == member.student_id).first()
        if enrollment:
            return enrollment, family.id
    return None, None


def resolve_enrollment_from_code(db: Session, text: str) -> Enrollment | None:
    return resolve_code(db, text)[0]
