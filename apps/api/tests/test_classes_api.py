"""Tests for the Classes CRUD API — classes are no longer hardcoded, so
admins can add/rename/retire them. Reuses the "transactions" permission, same as students.py."""
from datetime import date

import pytest

from database import _seed_classes
from models import Charge, Class, Enrollment, LibraryBook, Student, Term, Transaction


def test_classes_are_pre_seeded(client):
    resp = client.get("/classes/")
    assert resp.status_code == 200, resp.text
    codes = {c["code"] for c in resp.json()}
    assert {"PS", "N1", "B1", "S3"} <= codes


def test_create_class(client):
    resp = client.post("/classes/", json={"code": "X1", "name": "Extra Class 1"})
    assert resp.status_code == 201, resp.text
    body = resp.json()
    assert body["code"] == "X1"
    assert body["is_active"] is True


def test_create_class_rejects_duplicate_code(client):
    client.post("/classes/", json={"code": "X1", "name": "Extra Class 1"})
    resp = client.post("/classes/", json={"code": "X1", "name": "Duplicate"})
    assert resp.status_code == 400, resp.text


def test_update_class_name(client):
    created = client.post("/classes/", json={"code": "X1", "name": "Extra Class 1"}).json()
    resp = client.patch(f"/classes/{created['id']}", json={"name": "Renamed", "is_active": True})
    assert resp.status_code == 200, resp.text
    assert resp.json()["name"] == "Renamed"


def test_deactivate_class_blocks_new_enrollments(client, db_session):
    from datetime import date
    from models import Term

    created = client.post("/classes/", json={"code": "X1", "name": "Extra Class 1"}).json()
    client.patch(f"/classes/{created['id']}", json={"name": "Extra Class 1", "is_active": False})

    term = Term(name="Term", term_number=1, academic_year=2026, start_date=date(2026, 1, 1), end_date=date(2026, 4, 1))
    db_session.add(term)
    db_session.commit()
    db_session.refresh(term)

    student = client.post("/students/", json={"name": "Jane Doe"}).json()
    resp = client.post(f"/students/{student['id']}/enrollments", json={"term_id": term.id, "class_code": "X1"})
    assert resp.status_code == 400, resp.text


def _term(db_session):
    from datetime import date
    from models import Term

    term = Term(name="Term", term_number=1, academic_year=2026, start_date=date(2026, 1, 1), end_date=date(2026, 4, 1))
    db_session.add(term)
    db_session.commit()
    db_session.refresh(term)
    return term


BOOKS = {"name": "Books", "amount": 500, "payment_type": "book_money"}


def _owed(client, term, class_code):
    student = client.post("/students/", json={"name": "Jane Doe"}).json()
    client.post(f"/students/{student['id']}/enrollments", json={"term_id": term.id, "class_code": class_code})
    return client.get("/students/enrollments", params={"term_id": term.id}).json()[0]["charges"]


def test_new_class_with_payments_passes_them_to_its_students(client, db_session):
    term = _term(db_session)
    resp = client.post("/classes/", json={"code": "X1", "name": "Extra", "term_id": term.id, "add_charges": [BOOKS]})
    assert resp.status_code == 201, resp.text
    assert [c["name"] for c in _owed(client, term, "X1")] == ["Books"]


def test_editing_a_class_adds_and_removes_payments(client, db_session):
    term = _term(db_session)
    klass = client.post("/classes/", json={"code": "X1", "name": "Extra", "term_id": term.id, "add_charges": [BOOKS]}).json()
    old_id = client.get("/charges/", params={"term_id": term.id}).json()[0]["id"]

    resp = client.patch(f"/classes/{klass['id']}", json={
        "name": "Extra", "is_active": True, "term_id": term.id,
        "add_charges": [{"name": "Trip", "amount": 900, "payment_type": "party_money"}],
        "remove_charge_ids": [old_id],
    })
    assert resp.status_code == 200, resp.text
    assert [c["name"] for c in client.get("/charges/", params={"term_id": term.id}).json()] == ["Trip"]


def test_bad_class_payment_saves_nothing(client, db_session):
    term = _term(db_session)
    resp = client.post("/classes/", json={
        "code": "X1", "name": "Extra", "term_id": term.id,
        "add_charges": [BOOKS, {**BOOKS, "payment_type": "nope"}],
    })
    assert resp.status_code == 400, resp.text
    assert "X1" not in {c["code"] for c in client.get("/classes/").json()}
    assert client.get("/charges/", params={"term_id": term.id}).json() == []


def test_class_payments_need_a_term(client):
    resp = client.post("/classes/", json={"code": "X1", "name": "Extra", "add_charges": [BOOKS]})
    assert resp.status_code == 400, resp.text


def test_cannot_remove_another_classes_payment_or_one_with_money(client, db_session):
    term = _term(db_session)
    classes = {c["code"]: c["id"] for c in client.get("/classes/").json()}
    charge = client.post("/charges/", json={**BOOKS, "term_id": term.id, "class_code": "N1"}).json()
    body = {"name": "x", "is_active": True, "remove_charge_ids": [charge["id"]]}
    assert client.patch(f"/classes/{classes['B1']}", json=body).status_code == 400

    owed = _owed(client, term, "N1")
    row = client.get("/students/enrollments", params={"term_id": term.id}).json()[0]
    client.post(f"/students/{row['student_id']}/payments/record", json={
        "enrollment_id": row["enrollment_id"], "charge_id": owed[0]["id"], "amount": 100, "date": "2026-01-20",
    })
    assert client.patch(f"/classes/{classes['N1']}", json=body).status_code == 400


def _staff(db_session, name="Mrs Ade", is_active=True):
    from models import Staff

    member = Staff(full_name=name, role="Teacher", is_active=is_active, monthly_gross=90000, account_number="0123456789")
    db_session.add(member)
    db_session.commit()
    db_session.refresh(member)
    return member


def test_teacher_choices_expose_only_names_of_active_staff(client, db_session):
    member = _staff(db_session)
    _staff(db_session, name="Gone", is_active=False)
    assert client.get("/classes/teachers").json() == [{"id": member.id, "full_name": "Mrs Ade", "role": "Teacher"}]


def test_assign_keep_and_clear_the_class_teacher(client, db_session):
    member = _staff(db_session)
    klass = client.post("/classes/", json={"code": "X1", "name": "Extra", "teacher_id": member.id}).json()
    assert (klass["teacher_id"], klass["teacher_name"]) == (member.id, "Mrs Ade")

    kept = client.patch(f"/classes/{klass['id']}", json={"name": "Renamed", "is_active": True}).json()
    assert kept["teacher_name"] == "Mrs Ade"

    cleared = client.patch(f"/classes/{klass['id']}", json={"name": "Renamed", "is_active": True, "teacher_id": None}).json()
    assert (cleared["teacher_id"], cleared["teacher_name"]) == (None, None)


def test_teacher_must_be_active_staff(client, db_session):
    gone = _staff(db_session, is_active=False)
    for teacher_id in (gone.id, 999):
        resp = client.post("/classes/", json={"code": "X1", "name": "Extra", "teacher_id": teacher_id})
        assert resp.status_code == 400, resp.text


def test_deleting_the_staff_member_clears_the_class_teacher(client, db_session):
    member = _staff(db_session)
    client.post("/classes/", json={"code": "X1", "name": "Extra", "teacher_id": member.id})
    assert client.delete(f"/staff-directory/{member.id}").status_code == 204
    klass = next(c for c in client.get("/classes/").json() if c["code"] == "X1")
    assert klass["teacher_id"] is None


def _new_class(client, code="X1"):
    return client.post("/classes/", json={"code": code, "name": "Extra Class"}).json()


def _recode(client, class_id, code):
    return client.patch(f"/classes/{class_id}", json={"name": "Extra Class", "is_active": True, "code": code})


def _listed(client, class_id):
    return next(c for c in client.get("/classes/").json() if c["id"] == class_id)


def test_an_unused_class_code_can_be_changed(client):
    created = _new_class(client)

    resp = _recode(client, created["id"], "X2")

    assert resp.status_code == 200, resp.text
    assert (resp.json()["code"], resp.json()["code_locked"]) == ("X2", False)


def test_a_code_cannot_change_to_one_another_class_has(client):
    created = _new_class(client)

    assert _recode(client, created["id"], "B1").status_code == 400


@pytest.mark.parametrize("use", ["student", "payment", "bank record"])
def test_a_class_code_in_use_is_locked(client, db_session, use):
    created = _new_class(client)
    term = Term(name="Term", term_number=1, academic_year=2026, start_date=date(2026, 1, 1), end_date=date(2026, 4, 1))
    student = Student(name="Jane Doe")
    db_session.add_all([term, student])
    db_session.commit()
    if use == "student":
        db_session.add(Enrollment(student_id=student.id, term_id=term.id, class_code="X1", serial_number=1))
    elif use == "payment":
        db_session.add(Charge(name="Books", amount=500, payment_type="book_money", term_id=term.id, class_code="X1"))
    else:
        db_session.add(Transaction(type="income", amount=500, category="School Fee", date=date(2026, 2, 1), description="TRF mls/x1/26-101 fees"))
    db_session.commit()

    resp = _recode(client, created["id"], "X2")

    assert resp.status_code == 400, resp.text
    assert "used by" in resp.json()["detail"]
    assert _listed(client, created["id"])["code_locked"] is True


def test_primary_classes_are_renamed_to_basic(db_session):
    db_session.query(Class).delete()
    db_session.add_all([
        Class(code="P1", name="Primary 1"), Class(code="P2", name="Primary 2"), Class(code="P3", name="Lions"),
        LibraryBook(title="Maths", class_level="Primary 2", copies=1),
    ])
    student = Student(name="Jane Doe")
    term = Term(name="Term", term_number=1, academic_year=2026, start_date=date(2026, 1, 1), end_date=date(2026, 4, 1))
    db_session.add_all([student, term])
    db_session.commit()
    db_session.add(Enrollment(student_id=student.id, term_id=term.id, class_code="P2", serial_number=1))
    db_session.commit()

    _seed_classes()
    db_session.expire_all()

    # P2 has a student, so only its name changes; an edited class list is not refilled
    assert sorted((c.code, c.name) for c in db_session.query(Class)) == [("B1", "Basic 1"), ("P2", "Basic 2"), ("P3", "Lions")]
    assert db_session.query(LibraryBook).one().class_level == "Basic 2"
