"""Adding a student from a class page: one request, safe to retry."""
from models import Enrollment, Student
from tests.test_students_api import _make_term


def _add(client, term, key="key-1", class_code="N1"):
    return client.post("/students/", headers={"Idempotency-Key": key}, json={
        "name": "Chi Eze", "enroll": {"term_id": term.id, "class_code": class_code}})


def test_a_student_is_added_and_enrolled_in_one_request(client, db_session):
    term = _make_term(db_session)

    resp = _add(client, term)

    assert resp.status_code == 201, resp.text
    assert resp.json()["current_payment_reference"].startswith("MLS/N1/")
    assert db_session.query(Enrollment).count() == 1


def test_a_failed_enrollment_leaves_no_student_behind(client, db_session):
    term = _make_term(db_session)

    assert _add(client, term, class_code="ZZ").status_code == 400
    assert db_session.query(Student).count() == 0
    assert _add(client, term).status_code == 201  # the same key still works after a failure


def test_repeating_a_request_does_not_add_the_student_twice(client, db_session):
    term = _make_term(db_session)
    _add(client, term)

    assert _add(client, term).status_code == 409
    assert db_session.query(Student).count() == 1
