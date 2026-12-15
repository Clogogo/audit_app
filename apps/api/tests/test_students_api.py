"""Tests for the students/enrollments/payments API — Phase 2 of the student
payment-reconciliation feature. Reuses the "transactions" permission
(students are an attribution layer over existing Transaction rows, not a
separate access-controlled area)."""
from datetime import date

import pytest

from models import Term, Transaction


def _make_term(db_session, term_number=1, academic_year=2026, name="First Term"):
    term = Term(
        name=name, term_number=term_number, academic_year=academic_year,
        start_date=date(2026, 1, 1), end_date=date(2026, 4, 1),
    )
    db_session.add(term)
    db_session.commit()
    db_session.refresh(term)
    return term


def _make_transaction(db_session, amount=50000.0, description="School fees"):
    tx = Transaction(
        date=date(2026, 1, 15), description=description, amount=amount,
        type="income", category="Fees",
    )
    db_session.add(tx)
    db_session.commit()
    db_session.refresh(tx)
    return tx


def _create_student(client, name="Jane Doe", guardian_name="John Doe", guardian_phone="08012345678"):
    resp = client.post("/students/", json={
        "name": name, "guardian_name": guardian_name, "guardian_phone": guardian_phone,
    })
    assert resp.status_code == 201, resp.text
    return resp.json()


def test_create_and_list_student(client):
    student = _create_student(client)
    assert student["name"] == "Jane Doe"
    assert student["is_active"] is True

    listed = client.get("/students/").json()
    assert len(listed) == 1
    assert listed[0]["id"] == student["id"]


def test_student_has_no_payment_reference_before_enrollment(client):
    student = _create_student(client)
    assert student["current_payment_reference"] is None

    fetched = client.get(f"/students/{student['id']}").json()
    assert fetched["current_payment_reference"] is None


def test_student_shows_current_payment_reference_after_enrollment(client, db_session):
    term = _make_term(db_session, term_number=2)
    student = _create_student(client)
    client.post(f"/students/{student['id']}/enrollments", json={"term_id": term.id, "class_code": "PS"})

    fetched = client.get(f"/students/{student['id']}").json()
    assert fetched["current_payment_reference"] == "MLS/PS/26-201"

    listed = client.get("/students/").json()
    assert listed[0]["current_payment_reference"] == "MLS/PS/26-201"


def test_enroll_student_generates_correct_payment_reference(client, db_session):
    term = _make_term(db_session, term_number=1)
    student = _create_student(client)

    resp = client.post(f"/students/{student['id']}/enrollments", json={
        "term_id": term.id, "class_code": "N1",
    })
    assert resp.status_code == 201, resp.text
    enrollment = resp.json()
    assert enrollment["serial_number"] == 1
    assert enrollment["payment_reference"] == "MLS/N1/26-101"


def test_second_student_same_class_and_term_gets_next_serial(client, db_session):
    term = _make_term(db_session, term_number=2)
    student1 = _create_student(client, "First Student")
    student2 = _create_student(client, "Second Student")

    client.post(f"/students/{student1['id']}/enrollments", json={"term_id": term.id, "class_code": "N2"})
    resp2 = client.post(f"/students/{student2['id']}/enrollments", json={"term_id": term.id, "class_code": "N2"})

    assert resp2.json()["payment_reference"] == "MLS/N2/26-202"


def test_cannot_enroll_same_student_twice_in_same_term(client, db_session):
    term = _make_term(db_session)
    student = _create_student(client)
    client.post(f"/students/{student['id']}/enrollments", json={"term_id": term.id, "class_code": "N1"})

    resp = client.post(f"/students/{student['id']}/enrollments", json={"term_id": term.id, "class_code": "B1"})
    assert resp.status_code == 400, resp.text


def test_enrollment_rejects_unknown_class_code(client, db_session):
    term = _make_term(db_session)
    student = _create_student(client)

    resp = client.post(f"/students/{student['id']}/enrollments", json={"term_id": term.id, "class_code": "X9"})
    assert resp.status_code == 400, resp.text


def test_enrollment_rejects_term_with_no_term_number_set(client, db_session):
    term = Term(name="Legacy term", term_number=None, start_date=date(2026, 1, 1), end_date=date(2026, 4, 1))
    db_session.add(term)
    db_session.commit()
    db_session.refresh(term)
    student = _create_student(client)

    resp = client.post(f"/students/{student['id']}/enrollments", json={"term_id": term.id, "class_code": "N1"})
    assert resp.status_code == 400, resp.text


def test_enrollment_rejects_term_with_no_academic_year_set(client, db_session):
    term = Term(name="Undated term", term_number=1, academic_year=None, start_date=date(2026, 1, 1), end_date=date(2026, 4, 1))
    db_session.add(term)
    db_session.commit()
    db_session.refresh(term)
    student = _create_student(client)

    resp = client.post(f"/students/{student['id']}/enrollments", json={"term_id": term.id, "class_code": "N1"})
    assert resp.status_code == 400, resp.text


def test_serial_numbers_pool_across_terms_of_the_same_academic_year_via_api(client, db_session):
    term1 = _make_term(db_session, term_number=1, academic_year=2026, name="First Term")
    term2 = _make_term(db_session, term_number=2, academic_year=2026, name="Second Term")
    student1 = _create_student(client, "First Student")
    student2 = _create_student(client, "Second Student")

    first = client.post(f"/students/{student1['id']}/enrollments", json={"term_id": term1.id, "class_code": "N1"}).json()
    second = client.post(f"/students/{student2['id']}/enrollments", json={"term_id": term2.id, "class_code": "N1"}).json()

    # Same class, same academic year, different term -> serial continues (2),
    # even though term2 has never seen an N1 enrollment before.
    assert first["payment_reference"] == "MLS/N1/26-101"
    assert second["payment_reference"] == "MLS/N1/26-202"


def test_manual_payment_match_links_transaction_to_student(client, db_session):
    term = _make_term(db_session)
    student = _create_student(client)
    enrollment = client.post(
        f"/students/{student['id']}/enrollments", json={"term_id": term.id, "class_code": "N1"}
    ).json()
    tx = _make_transaction(db_session)

    resp = client.post(f"/students/{student['id']}/payments", json={
        "enrollment_id": enrollment["id"], "transaction_id": tx.id, "payment_type": "school_fee",
    })
    assert resp.status_code == 201, resp.text
    payment = resp.json()
    assert payment["match_method"] == "linked"
    assert payment["payment_type"] == "school_fee"
    assert payment["transaction_id"] == tx.id

    payments = client.get(f"/students/{student['id']}/payments").json()
    assert len(payments) == 1
    assert payments[0]["transaction_id"] == tx.id


def test_a_transaction_cannot_be_matched_to_two_students(client, db_session):
    term = _make_term(db_session)
    student1 = _create_student(client, "First Student")
    student2 = _create_student(client, "Second Student")
    enrollment1 = client.post(
        f"/students/{student1['id']}/enrollments", json={"term_id": term.id, "class_code": "N1"}
    ).json()
    enrollment2 = client.post(
        f"/students/{student2['id']}/enrollments", json={"term_id": term.id, "class_code": "N2"}
    ).json()
    tx = _make_transaction(db_session)

    first = client.post(f"/students/{student1['id']}/payments", json={
        "enrollment_id": enrollment1["id"], "transaction_id": tx.id, "payment_type": "school_fee",
    })
    assert first.status_code == 201, first.text

    second = client.post(f"/students/{student2['id']}/payments", json={
        "enrollment_id": enrollment2["id"], "transaction_id": tx.id, "payment_type": "school_fee",
    })
    assert second.status_code == 400, second.text


def test_payment_match_rejects_enrollment_belonging_to_a_different_student(client, db_session):
    term = _make_term(db_session)
    student1 = _create_student(client, "First Student")
    student2 = _create_student(client, "Second Student")
    enrollment1 = client.post(
        f"/students/{student1['id']}/enrollments", json={"term_id": term.id, "class_code": "N1"}
    ).json()
    tx = _make_transaction(db_session)

    # enrollment1 belongs to student1, not student2 — this must be rejected.
    resp = client.post(f"/students/{student2['id']}/payments", json={
        "enrollment_id": enrollment1["id"], "transaction_id": tx.id, "payment_type": "school_fee",
    })
    assert resp.status_code == 400, resp.text


def test_auto_match_links_transactions_whose_description_has_a_payment_code(client, db_session):
    term = _make_term(db_session, term_number=1)
    student = _create_student(client)
    client.post(f"/students/{student['id']}/enrollments", json={"term_id": term.id, "class_code": "N1"})
    tx = _make_transaction(db_session, description="NIP/TRF/Jane Doe MLS/N1/26-101 lesson fee payment")

    resp = client.post("/students/auto-match")
    assert resp.status_code == 200, resp.text
    result = resp.json()
    assert result["matched"] == 1

    payments = client.get(f"/students/{student['id']}/payments").json()
    assert len(payments) == 1
    assert payments[0]["transaction_id"] == tx.id
    assert payments[0]["match_method"] == "exact_code"
    assert payments[0]["payment_type"] == "lesson_fee"


def test_auto_match_skips_transactions_without_a_recognizable_code(client, db_session):
    _make_transaction(db_session, description="Random bank transfer, no code")

    resp = client.post("/students/auto-match")
    assert resp.status_code == 200, resp.text
    assert resp.json()["matched"] == 0


def test_auto_match_skips_transactions_already_matched_to_a_student(client, db_session):
    term = _make_term(db_session, term_number=1)
    student = _create_student(client)
    enrollment = client.post(
        f"/students/{student['id']}/enrollments", json={"term_id": term.id, "class_code": "N1"}
    ).json()
    tx = _make_transaction(db_session, description="MLS/N1/26-101 school fees")
    client.post(f"/students/{student['id']}/payments", json={
        "enrollment_id": enrollment["id"], "transaction_id": tx.id, "payment_type": "school_fee",
    })

    resp = client.post("/students/auto-match")
    assert resp.json()["matched"] == 0


def test_enrollments_for_term_groups_students_by_class(client, db_session):
    term = _make_term(db_session, term_number=1)
    other_term = _make_term(db_session, term_number=2, name="Second Term")
    s1 = _create_student(client, "Ada")
    s2 = _create_student(client, "Bola")
    s3 = _create_student(client, "Chidi")
    client.post(f"/students/{s1['id']}/enrollments", json={"term_id": term.id, "class_code": "N1"})
    client.post(f"/students/{s2['id']}/enrollments", json={"term_id": term.id, "class_code": "N1"})
    client.post(f"/students/{s3['id']}/enrollments", json={"term_id": term.id, "class_code": "B1"})
    # Enrolled in a different term — must not show up for `term`.
    client.post(f"/students/{s1['id']}/enrollments", json={"term_id": other_term.id, "class_code": "B1"})

    resp = client.get(f"/students/enrollments", params={"term_id": term.id})
    assert resp.status_code == 200, resp.text
    rows = resp.json()
    assert len(rows) == 3
    by_class = {}
    for row in rows:
        by_class.setdefault(row["class_code"], []).append(row["student_name"])
    assert sorted(by_class["N1"]) == ["Ada", "Bola"]
    assert by_class["B1"] == ["Chidi"]
    n1_row = next(r for r in rows if r["student_name"] == "Ada")
    assert n1_row["payment_reference"] == "MLS/N1/26-101"
    assert n1_row["student_id"] == s1["id"]


def test_record_payment_creates_transaction_and_links_it(client, db_session):
    term = _make_term(db_session, term_number=1)
    student = _create_student(client)
    enrollment = client.post(
        f"/students/{student['id']}/enrollments", json={"term_id": term.id, "class_code": "N1"}
    ).json()

    resp = client.post(f"/students/{student['id']}/payments/record", json={
        "enrollment_id": enrollment["id"], "amount": 50000, "date": "2026-01-20",
        "payment_type": "school_fee", "description": "Term 1 school fees",
    })
    assert resp.status_code == 201, resp.text
    payment = resp.json()
    assert payment["payment_type"] == "school_fee"
    assert payment["match_method"] == "manual"

    tx = db_session.get(Transaction, payment["transaction_id"])
    assert tx is not None
    assert tx.type == "income"
    assert tx.amount == 50000
    assert tx.description == "Term 1 school fees"
    assert tx.date == date(2026, 1, 20)

    payments = client.get(f"/students/{student['id']}/payments").json()
    assert len(payments) == 1
    assert payments[0]["transaction_id"] == tx.id


def test_record_payment_rejects_unknown_payment_type(client, db_session):
    term = _make_term(db_session, term_number=1)
    student = _create_student(client)
    enrollment = client.post(
        f"/students/{student['id']}/enrollments", json={"term_id": term.id, "class_code": "N1"}
    ).json()

    resp = client.post(f"/students/{student['id']}/payments/record", json={
        "enrollment_id": enrollment["id"], "amount": 1000, "date": "2026-01-20", "payment_type": "bogus",
    })
    assert resp.status_code == 400, resp.text


def test_record_payment_rejects_enrollment_belonging_to_a_different_student(client, db_session):
    term = _make_term(db_session, term_number=1)
    student1 = _create_student(client, "First Student")
    student2 = _create_student(client, "Second Student")
    enrollment1 = client.post(
        f"/students/{student1['id']}/enrollments", json={"term_id": term.id, "class_code": "N1"}
    ).json()

    resp = client.post(f"/students/{student2['id']}/payments/record", json={
        "enrollment_id": enrollment1["id"], "amount": 1000, "date": "2026-01-20", "payment_type": "school_fee",
    })
    assert resp.status_code == 400, resp.text
