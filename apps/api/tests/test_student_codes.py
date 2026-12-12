"""Tests for student payment-reference code generation and serial-number
assignment — Phase 1 of the student-payment reconciliation feature.

Format: MLS/{class_code}/{term_number}{serial:02d}, e.g. MLS/N1/126 means
Nursery 1, term 1, student serial 26 for that class+term. The code is tied
to an Enrollment (class+term), not permanently to a Student, since it
changes every term as students are promoted."""
from datetime import date

import pytest

from models import Enrollment, Student, Term
from utils.student_codes import (
    generate_payment_reference,
    next_serial_number,
    parse_payment_reference,
)


def _make_term(db_session, term_number=1, name="First Term"):
    term = Term(name=name, term_number=term_number, start_date=date(2026, 1, 1), end_date=date(2026, 4, 1))
    db_session.add(term)
    db_session.commit()
    db_session.refresh(term)
    return term


def _make_student(db_session, name="Test Student"):
    student = Student(name=name)
    db_session.add(student)
    db_session.commit()
    db_session.refresh(student)
    return student


def test_first_student_in_a_class_and_term_gets_serial_one(db_session):
    term = _make_term(db_session)
    assert next_serial_number(db_session, term_id=term.id, class_code="N1") == 1


def test_serial_numbers_increment_per_class_and_term(db_session):
    term = _make_term(db_session)
    student = _make_student(db_session, "First Student")
    db_session.add(Enrollment(student_id=student.id, term_id=term.id, class_code="N1", serial_number=1))
    db_session.commit()

    assert next_serial_number(db_session, term_id=term.id, class_code="N1") == 2


def test_serial_numbers_are_scoped_per_class_not_shared(db_session):
    term = _make_term(db_session)
    student = _make_student(db_session, "Nursery Student")
    db_session.add(Enrollment(student_id=student.id, term_id=term.id, class_code="N1", serial_number=1))
    db_session.commit()

    # A different class in the same term starts its own count at 1.
    assert next_serial_number(db_session, term_id=term.id, class_code="N2") == 1


def test_serial_numbers_are_scoped_per_term_not_shared_across_terms(db_session):
    term1 = _make_term(db_session, term_number=1, name="First Term")
    term2 = _make_term(db_session, term_number=2, name="Second Term")
    student = _make_student(db_session, "Returning Student")
    db_session.add(Enrollment(student_id=student.id, term_id=term1.id, class_code="N1", serial_number=1))
    db_session.commit()

    # Same class, new term -> starts over at 1, even though N1 already has
    # a student enrolled there in term1.
    assert next_serial_number(db_session, term_id=term2.id, class_code="N1") == 1


@pytest.mark.parametrize("class_code,term_number,serial,expected", [
    ("N1", 1, 26, "MLS/N1/126"),
    ("N2", 2, 27, "MLS/N2/227"),
    ("P6", 3, 5, "MLS/P6/305"),
    ("J1", 1, 100, "MLS/J1/1100"),
])
def test_generate_payment_reference_matches_agreed_format(class_code, term_number, serial, expected):
    assert generate_payment_reference(class_code, term_number, serial) == expected


@pytest.mark.parametrize("code,expected", [
    ("MLS/N1/126", ("N1", 1, 26)),
    ("MLS/N2/227", ("N2", 2, 27)),
    ("MLS/P6/305", ("P6", 3, 5)),
    ("MLS/J1/1100", ("J1", 1, 100)),
    ("MLS/PS/112", ("PS", 1, 12)),
    ("MLS/K/205", ("K", 2, 5)),
    ("MLS/S3/350", ("S3", 3, 50)),
])
def test_parse_payment_reference_round_trips_with_generate(code, expected):
    assert parse_payment_reference(code) == expected


def test_parse_payment_reference_finds_a_code_embedded_in_a_longer_description():
    # Real bank narrations are never just the bare code — a parent's
    # transfer description typically has their name, the bank's own
    # reference, etc. around it.
    description = "NIP/TRF/John Doe MLS/N1/126 school fees payment"
    assert parse_payment_reference(description) == ("N1", 1, 26)


@pytest.mark.parametrize("junk", [
    "",
    "not a code",
    "MLS/N1/",
    "MLS//126",
    "MLS/X9/126",  # X9 is not a real class code
    "MLS/N1/4126",  # 4 is not a valid term digit (only 1/2/3 exist)
])
def test_parse_payment_reference_rejects_malformed_or_invalid_input(junk):
    assert parse_payment_reference(junk) is None
