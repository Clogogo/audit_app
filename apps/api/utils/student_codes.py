"""Payment-reference code generation and parsing for student fee matching.

Format: MLS/{class_code}/{term_number}{serial:02d}, e.g. MLS/N1/126 means
Nursery 1, term 1, student serial 26 for that class+term. The code is tied
to an Enrollment (class+term), not permanently to a Student, since it
changes every term as students are promoted.
"""
import re

from sqlalchemy import func
from sqlalchemy.orm import Session

from models import Enrollment

CLASS_CODES = [
    "PS", "K",
    "N1", "N2",
    "P1", "P2", "P3", "P4", "P5", "P6",
    "J1", "J2", "J3",
    "S1", "S2", "S3",
]

_VALID_TERM_DIGITS = {"1", "2", "3"}

_CODE_PATTERN = re.compile(
    r"MLS/(" + "|".join(sorted(CLASS_CODES, key=len, reverse=True)) + r")/(\d)(\d+)"
)


def next_serial_number(db: Session, term_id: int, class_code: str) -> int:
    """The next available serial number for a class within a term — one past
    the highest serial already assigned, or 1 if the class has no
    enrollments yet this term."""
    highest = (
        db.query(func.max(Enrollment.serial_number))
        .filter(Enrollment.term_id == term_id, Enrollment.class_code == class_code)
        .scalar()
    )
    return (highest or 0) + 1


def generate_payment_reference(class_code: str, term_number: int, serial_number: int) -> str:
    return f"MLS/{class_code}/{term_number}{serial_number:02d}"


def parse_payment_reference(text: str) -> tuple[str, int, int] | None:
    """Extract (class_code, term_number, serial_number) from a bank
    description that contains a payment-reference code, or None if no
    recognizable code is present. Searches rather than anchors, since a
    real bank narration is never just the bare code."""
    match = _CODE_PATTERN.search(text or "")
    if not match:
        return None
    class_code, term_digit, serial_digits = match.groups()
    if term_digit not in _VALID_TERM_DIGITS:
        return None
    return class_code, int(term_digit), int(serial_digits)
