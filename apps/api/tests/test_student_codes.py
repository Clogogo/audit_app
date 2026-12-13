"""Tests for student payment-reference code generation and serial-number
assignment — Phase 1 of the student-payment reconciliation feature.

Format: MLS/{class_code}/{yy}-{term_number}{serial:02d}, e.g. MLS/N1/26-126
means Nursery 1, 2026/2027 academic year, term 1, student serial 26 for
that class+year. The code is tied to an Enrollment (class+term), not
permanently to a Student, since it changes every term as students are
promoted."""
from datetime import date

import pytest

from models import Enrollment, Student, Term
from utils.student_codes import (
    detect_payment_type,
    generate_payment_reference,
    next_serial_number,
    parse_payment_reference,
    resolve_enrollment_from_code,
)


def _make_term(db_session, term_number=1, academic_year=2026, name="First Term"):
    term = Term(
        name=name, term_number=term_number, academic_year=academic_year,
        start_date=date(2026, 1, 1), end_date=date(2026, 4, 1),
    )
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


def test_first_student_in_a_class_and_year_gets_serial_one(db_session):
    term = _make_term(db_session, academic_year=2026)
    assert next_serial_number(db_session, academic_year=2026, class_code="N1") == 1


def test_serial_numbers_increment_per_class_and_year(db_session):
    term = _make_term(db_session, academic_year=2026)
    student = _make_student(db_session, "First Student")
    db_session.add(Enrollment(student_id=student.id, term_id=term.id, class_code="N1", serial_number=1))
    db_session.commit()

    assert next_serial_number(db_session, academic_year=2026, class_code="N1") == 2


def test_serial_numbers_are_scoped_per_class_not_shared(db_session):
    term = _make_term(db_session, academic_year=2026)
    student = _make_student(db_session, "Nursery Student")
    db_session.add(Enrollment(student_id=student.id, term_id=term.id, class_code="N1", serial_number=1))
    db_session.commit()

    # A different class in the same year starts its own count at 1.
    assert next_serial_number(db_session, academic_year=2026, class_code="N2") == 1


def test_serial_numbers_pool_across_terms_of_the_same_academic_year(db_session):
    term1 = _make_term(db_session, term_number=1, academic_year=2026, name="First Term")
    term2 = _make_term(db_session, term_number=2, academic_year=2026, name="Second Term")
    student = _make_student(db_session, "Returning Student")
    db_session.add(Enrollment(student_id=student.id, term_id=term1.id, class_code="N1", serial_number=1))
    db_session.commit()

    # Same class, same academic year, a later term -> continues the count
    # rather than resetting, since the serial pool is shared for the year.
    assert next_serial_number(db_session, academic_year=2026, class_code="N1") == 2


def test_serial_numbers_reset_for_a_new_academic_year(db_session):
    term1 = _make_term(db_session, term_number=1, academic_year=2025, name="First Term 2025")
    _make_term(db_session, term_number=1, academic_year=2026, name="First Term 2026")
    student = _make_student(db_session, "Previous Year Student")
    db_session.add(Enrollment(student_id=student.id, term_id=term1.id, class_code="N1", serial_number=1))
    db_session.commit()

    # A new academic year starts its own count at 1, even though N1 already
    # has a student enrolled there in the previous year.
    assert next_serial_number(db_session, academic_year=2026, class_code="N1") == 1


@pytest.mark.parametrize("class_code,academic_year,term_number,serial,expected", [
    ("N1", 2026, 1, 26, "MLS/N1/26-126"),
    ("N2", 2026, 2, 27, "MLS/N2/26-227"),
    ("P6", 2026, 3, 5, "MLS/P6/26-305"),
    ("J1", 2025, 1, 100, "MLS/J1/25-1100"),
])
def test_generate_payment_reference_matches_agreed_format(class_code, academic_year, term_number, serial, expected):
    assert generate_payment_reference(class_code, academic_year, term_number, serial) == expected


@pytest.mark.parametrize("code,expected", [
    ("MLS/N1/26-126", ("N1", 2026, 1, 26)),
    ("MLS/N2/26-227", ("N2", 2026, 2, 27)),
    ("MLS/P6/26-305", ("P6", 2026, 3, 5)),
    ("MLS/J1/25-1100", ("J1", 2025, 1, 100)),
    ("MLS/PS/26-112", ("PS", 2026, 1, 12)),
    ("MLS/K/26-205", ("K", 2026, 2, 5)),
    ("MLS/S3/26-350", ("S3", 2026, 3, 50)),
])
def test_parse_payment_reference_round_trips_with_generate(code, expected):
    assert parse_payment_reference(code) == expected


def test_parse_payment_reference_finds_a_code_embedded_in_a_longer_description():
    # Real bank narrations are never just the bare code — a parent's
    # transfer description typically has their name, the bank's own
    # reference, etc. around it.
    description = "NIP/TRF/John Doe MLS/N1/26-126 school fees payment"
    assert parse_payment_reference(description) == ("N1", 2026, 1, 26)


@pytest.mark.parametrize("junk", [
    "",
    "not a code",
    "MLS/N1/",
    "MLS//26-126",
    "MLS/N1/26-4126",  # 4 is not a valid term digit (only 1/2/3 exist)
    "MLS/N1/126",  # missing the year segment
])
def test_parse_payment_reference_rejects_malformed_or_invalid_input(junk):
    assert parse_payment_reference(junk) is None


@pytest.mark.parametrize("description,expected", [
    ("NIP/TRF/Jane Doe MLS/N1/26-126 lesson fee payment", "lesson_fee"),
    ("NIP/TRF/Jane Doe MLS/N1/26-126 for lecture classes", "lesson_fee"),
    ("MLS/N1/26-126 end of term party money", "party_money"),
    ("MLS/N1/26-126 book money for textbooks", "book_money"),
    ("MLS/N1/26-126 school fees first instalment", "school_fee"),
    ("MLS/N1/26-126 payment", "school_fee"),  # default when no keyword matches
])
def test_detect_payment_type_from_description_keywords(description, expected):
    assert detect_payment_type(description) == expected


def test_resolve_enrollment_from_code_finds_the_matching_enrollment(db_session):
    term = _make_term(db_session, term_number=1, academic_year=2026, name="Term 1 2026")
    student = _make_student(db_session, "Coded Student")
    enrollment = Enrollment(student_id=student.id, term_id=term.id, class_code="N1", serial_number=26)
    db_session.add(enrollment)
    db_session.commit()

    found = resolve_enrollment_from_code(db_session, "MLS/N1/26-126 school fees")
    assert found is not None
    assert found.id == enrollment.id


def test_resolve_enrollment_from_code_disambiguates_by_year_alone(db_session):
    # Same class+serial, different academic years -> the code's year digits
    # alone (no transaction date needed) pick the right one.
    old_term = _make_term(db_session, term_number=1, academic_year=2025, name="Term 1 2025")
    new_term = _make_term(db_session, term_number=1, academic_year=2026, name="Term 1 2026")
    student = _make_student(db_session, "Repeat Serial Student")
    old_enrollment = Enrollment(student_id=student.id, term_id=old_term.id, class_code="N1", serial_number=5)
    new_enrollment = Enrollment(student_id=student.id, term_id=new_term.id, class_code="N1", serial_number=5)
    db_session.add_all([old_enrollment, new_enrollment])
    db_session.commit()

    assert resolve_enrollment_from_code(db_session, "MLS/N1/25-105").id == old_enrollment.id
    assert resolve_enrollment_from_code(db_session, "MLS/N1/26-105").id == new_enrollment.id


def test_resolve_enrollment_from_code_returns_none_when_no_code_or_no_match(db_session):
    assert resolve_enrollment_from_code(db_session, "no code here") is None
    assert resolve_enrollment_from_code(db_session, "MLS/N1/26-199") is None
    # X9 is syntactically a code but matches no real Enrollment, since
    # class-code validity is no longer checked at parse time.
    assert resolve_enrollment_from_code(db_session, "MLS/X9/26-199") is None
