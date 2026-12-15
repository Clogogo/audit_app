"""Charges — what the UI calls a "payment": a fee assigned to a whole class or
to one student, which money received is then recorded against."""
from models import AuditLog, Term, Transaction

from tests.test_students_api import _create_student, _make_term, _make_transaction


def _enrol(client, term, name="Jane Doe", class_code="N1"):
    student = _create_student(client, name=name)
    resp = client.post(f"/students/{student['id']}/enrollments", json={"term_id": term.id, "class_code": class_code})
    assert resp.status_code == 201, resp.text
    return student, resp.json()


def _charge(client, term, amount=2000, payment_type="party_money", **target):
    return client.post("/charges/", json={
        "name": "Excursion", "amount": amount, "payment_type": payment_type, "term_id": term.id, **target,
    })


def _roster(client, term):
    rows = client.get("/students/enrollments", params={"term_id": term.id}).json()
    return {r["student_name"]: r for r in rows}


def _record(client, student, enrollment, amount, **extra):
    return client.post(f"/students/{student['id']}/payments/record", json={
        "enrollment_id": enrollment["id"], "amount": amount, "date": "2026-01-20", **extra,
    })


def test_class_payment_shows_on_every_student_in_that_class_only(client, db_session):
    term = _make_term(db_session)
    _enrol(client, term, "Ada")
    _enrol(client, term, "Bola")
    _enrol(client, term, "Chidi", class_code="B1")

    resp = _charge(client, term, class_code="N1")
    assert resp.status_code == 201, resp.text
    assert resp.json()["student_count"] == 2
    assert resp.json()["target_name"] == "Nursery 1"

    roster = _roster(client, term)
    assert [c["name"] for c in roster["Ada"]["charges"]] == ["Excursion"]
    assert [c["name"] for c in roster["Bola"]["charges"]] == ["Excursion"]
    assert roster["Chidi"]["charges"] == []
    assert roster["Ada"]["total_due"] == 2000


def test_class_payment_reaches_students_enrolled_afterwards(client, db_session):
    term = _make_term(db_session)
    _charge(client, term, class_code="N1")
    _enrol(client, term, "Late Joiner")
    assert _roster(client, term)["Late Joiner"]["total_due"] == 2000


def test_student_payment_links_only_that_student(client, db_session):
    term = _make_term(db_session)
    ada, _ = _enrol(client, term, "Ada")
    _enrol(client, term, "Bola")

    resp = _charge(client, term, student_id=ada["id"])
    assert resp.status_code == 201, resp.text
    assert resp.json()["target_name"] == "Ada"

    roster = _roster(client, term)
    assert len(roster["Ada"]["charges"]) == 1
    assert roster["Bola"]["charges"] == []


def test_many_payments_stack_on_one_student(client, db_session):
    term = _make_term(db_session)
    ada, _ = _enrol(client, term, "Ada")
    _charge(client, term, amount=2000, class_code="N1")
    _charge(client, term, amount=3000, class_code="N1")
    _charge(client, term, amount=500, student_id=ada["id"])

    row = _roster(client, term)["Ada"]
    assert len(row["charges"]) == 3
    assert row["total_due"] == 5500


def test_money_recorded_against_a_payment_marks_only_that_one_paid(client, db_session):
    term = _make_term(db_session)
    ada, enrollment = _enrol(client, term, "Ada")
    _charge(client, term, amount=2000, class_code="N1")
    second = _charge(client, term, amount=2000, class_code="N1").json()

    resp = _record(client, ada, enrollment, 2000, charge_id=second["id"])
    assert resp.status_code == 201, resp.text
    assert resp.json()["payment_type"] == "party_money"

    row = _roster(client, term)["Ada"]
    assert [c["paid"] for c in row["charges"]] == [0, 2000]
    assert row["amount_paid"] == 2000
    listed = client.get("/charges/", params={"term_id": term.id}).json()
    assert {c["id"]: c["collected"] for c in listed}[second["id"]] == 2000


def test_money_without_a_payment_fills_oldest_of_the_same_type_first(client, db_session):
    term = _make_term(db_session)
    ada, enrollment = _enrol(client, term, "Ada")
    _charge(client, term, amount=2000, class_code="N1")
    _charge(client, term, amount=2000, class_code="N1")
    _charge(client, term, amount=900, payment_type="book_money", class_code="N1")

    assert _record(client, ada, enrollment, 3000, payment_type="party_money").status_code == 201

    assert [c["paid"] for c in _roster(client, term)["Ada"]["charges"]] == [2000, 1000, 0]


def test_cannot_record_against_someone_elses_payment(client, db_session):
    term = _make_term(db_session)
    ada, enrollment = _enrol(client, term, "Ada")
    bola, _ = _enrol(client, term, "Bola")
    theirs = _charge(client, term, student_id=bola["id"]).json()
    assert _record(client, ada, enrollment, 100, charge_id=theirs["id"]).status_code == 400


def test_recording_needs_a_positive_amount_and_a_payment_or_type(client, db_session):
    term = _make_term(db_session)
    ada, enrollment = _enrol(client, term, "Ada")
    assert _record(client, ada, enrollment, 0, payment_type="school_fee").status_code == 422
    assert _record(client, ada, enrollment, 100).status_code == 400


def test_payment_needs_exactly_one_target(client, db_session):
    term = _make_term(db_session)
    ada, _ = _enrol(client, term, "Ada")
    assert _charge(client, term).status_code == 422
    assert _charge(client, term, class_code="N1", student_id=ada["id"]).status_code == 422


def test_payment_input_is_validated(client, db_session):
    term = _make_term(db_session)
    assert _charge(client, term, amount=0, class_code="N1").status_code == 422
    assert _charge(client, term, class_code="ZZ").status_code == 400
    assert _charge(client, term, payment_type="nope", class_code="N1").status_code == 400
    assert _charge(client, term, student_id=999).status_code == 404


def test_student_payment_requires_enrollment_that_term(client, db_session):
    term = _make_term(db_session)
    student = _create_student(client)
    resp = _charge(client, term, student_id=student["id"])
    assert resp.status_code == 400
    assert "Enroll" in resp.json()["detail"]


def test_edit_and_delete_payment(client, db_session):
    term = _make_term(db_session)
    charge = _charge(client, term, class_code="N1").json()

    resp = client.patch(f"/charges/{charge['id']}", json={"name": "Trip", "amount": 2500})
    assert resp.status_code == 200, resp.text
    assert (resp.json()["name"], resp.json()["amount"]) == ("Trip", 2500)

    assert client.delete(f"/charges/{charge['id']}").status_code == 204
    assert client.get("/charges/", params={"term_id": term.id}).json() == []


def test_payment_with_money_recorded_cannot_be_deleted(client, db_session):
    term = _make_term(db_session)
    ada, enrollment = _enrol(client, term, "Ada")
    charge = _charge(client, term, class_code="N1").json()
    _record(client, ada, enrollment, 100, charge_id=charge["id"])
    assert client.delete(f"/charges/{charge['id']}").status_code == 400


def test_recorded_money_is_audit_logged(client, db_session):
    term = _make_term(db_session)
    ada, enrollment = _enrol(client, term, "Ada")
    tx_id = _record(client, ada, enrollment, 100, payment_type="school_fee").json()["transaction_id"]
    log = db_session.query(AuditLog).filter(AuditLog.entity_type == "transaction", AuditLog.entity_id == tx_id).one()
    assert log.action == "create"


def test_undo_recorded_money_removes_the_income_and_reopens_the_payment(client, db_session):
    term = _make_term(db_session)
    ada, enrollment = _enrol(client, term, "Ada")
    charge = _charge(client, term, class_code="N1").json()
    tx_id = _record(client, ada, enrollment, 2000, charge_id=charge["id"]).json()["transaction_id"]
    receipt = _roster(client, term)["Ada"]["receipts"][0]
    assert (receipt["amount"], receipt["label"], receipt["date"]) == (2000, "Excursion", "2026-01-20")

    assert client.delete(f"/students/payments/{receipt['id']}").status_code == 204

    row = _roster(client, term)["Ada"]
    assert (row["receipts"], row["amount_paid"], row["charges"][0]["paid"]) == ([], 0, 0)
    assert db_session.get(Transaction, tx_id) is None
    actions = [a.action for a in db_session.query(AuditLog).filter(
        AuditLog.entity_type == "transaction", AuditLog.entity_id == tx_id,
    )]
    assert sorted(actions) == ["create", "delete"]
    assert client.delete(f"/charges/{charge['id']}").status_code == 204


def test_undo_of_a_linked_bank_transaction_keeps_the_transaction(client, db_session):
    term = _make_term(db_session)
    ada, enrollment = _enrol(client, term, "Ada")
    tx = _make_transaction(db_session)
    payment = client.post(f"/students/{ada['id']}/payments", json={
        "enrollment_id": enrollment["id"], "transaction_id": tx.id, "payment_type": "school_fee",
    }).json()

    assert client.delete(f"/students/payments/{payment['id']}").status_code == 204

    assert _roster(client, term)["Ada"]["receipts"] == []
    db_session.expire_all()
    assert db_session.get(Transaction, tx.id) is not None


def test_undo_unknown_payment_is_404(client):
    assert client.delete("/students/payments/999").status_code == 404


def test_deleting_the_transaction_also_drops_the_student_payment(client, db_session):
    term = _make_term(db_session)
    ada, enrollment = _enrol(client, term, "Ada")
    charge = _charge(client, term, class_code="N1").json()
    tx_id = _record(client, ada, enrollment, 2000, charge_id=charge["id"]).json()["transaction_id"]

    assert client.delete(f"/transactions/{tx_id}").status_code == 200

    assert client.get(f"/students/{ada['id']}/payments").json() == []
    assert client.delete(f"/charges/{charge['id']}").status_code == 204
