"""Regression tests for the fourth review: paid fees must show as paid."""
from models import PaymentType, StudentPayment, Transaction

from tests.test_charges_api import _charge, _enrol, _record, _roster
from tests.test_enrollment_review_fixes import _auto_match, _bank_credit
from tests.test_students_api import _make_term


def _fee(client, term, name, amount, class_code="N1"):
    resp = client.post("/charges/", json={"name": name, "amount": amount, "term_id": term.id, "class_code": class_code})
    assert resp.status_code == 201, resp.text
    return resp.json()


def _paid(client, term):
    return {c["name"]: c["paid"] for c in _roster(client, term)["Jane Doe"]["charges"]}


def _narrated(db, enrollment, text, amount=2000):
    return _bank_credit(db, amount=amount, description=f"{text} {enrollment['payment_reference']}")


# 1. naming a fee never strands the money

def test_a_plural_name_is_the_same_payment_name(client, db_session):
    term = _make_term(db_session)
    assert _fee(client, term, "School Fees", 2000, "B1")["payment_type"] == "school_fee"
    assert client.post("/payment-types/", json={"key": "x", "label": "book  MONEYS"}).status_code == 400
    party = db_session.query(PaymentType).filter(PaymentType.key == "party_money").one()
    assert client.patch(f"/payment-types/{party.id}", json={"label": "School Fees"}).status_code == 400
    assert client.patch(f"/payment-types/{party.id}", json={"label": "Party Monies"}).status_code == 200


def test_money_naming_a_fee_the_student_does_not_owe_pays_what_they_do(client, db_session):
    term = _make_term(db_session)
    _fee(client, term, "Uniform", 500, "B1")   # another class's
    _, enrollment = _enrol(client, term)
    _fee(client, term, "School Fee", 2000)
    _narrated(db_session, enrollment, "uniform")

    _auto_match(client)

    assert _paid(client, term) == {"School Fee": 2000}


def test_money_pays_the_named_fee_first_and_the_rest_pays_others(client, db_session):
    term = _make_term(db_session)
    _, enrollment = _enrol(client, term)
    _fee(client, term, "School Fee", 2000)
    _fee(client, term, "Uniform", 500)
    _narrated(db_session, enrollment, "uniform", amount=2500)

    _auto_match(client)

    assert _paid(client, term) == {"School Fee": 2000, "Uniform": 500}


def test_a_plural_in_the_narration_still_names_the_fee(client, db_session):
    term = _make_term(db_session)
    _, enrollment = _enrol(client, term)
    _fee(client, term, "Uniform", 500)
    _fee(client, term, "School Fee", 2000)
    _narrated(db_session, enrollment, "school fees and uniform")

    _auto_match(client)

    assert _paid(client, term) == {"School Fee": 2000, "Uniform": 0}


# 2. keeping one of a pair does not change how bank money is shared out

def test_keeping_the_other_record_of_an_auto_matched_payment_keeps_the_fee_paid(client, db_session):
    term = _make_term(db_session)
    _, enrollment = _enrol(client, term)
    _fee(client, term, "Tuition", 2000)
    matched = _narrated(db_session, enrollment, "TRF")
    _auto_match(client)
    other = _narrated(db_session, enrollment, "TRF")
    db_session.get(Transaction, other.id).duplicate_of_id = matched.id
    db_session.commit()

    assert client.post(f"/duplicates/{other.id}/keep").status_code == 200

    assert _paid(client, term) == {"Tuition": 2000}
    db_session.expire_all()
    assert db_session.query(StudentPayment).one().match_method == "exact_code"


# 3. undone bank money can be picked again

def test_an_undone_bank_payment_is_offered_again(client, db_session):
    term = _make_term(db_session)
    student, enrollment = _enrol(client, term)
    other_student, other = _enrol(client, term, "Bola")
    bank = _narrated(db_session, enrollment, "TRF")
    _auto_match(client)
    client.delete(f"/students/payments/{_roster(client, term)['Jane Doe']['receipts'][0]['id']}")

    for who, where in ((student, enrollment), (other_student, other)):  # and to whoever it really was for
        resp = _record(client, who, where, 2000, payment_type="school_fee")
        assert resp.status_code == 409, resp.text
        assert [p["id"] for p in resp.json()["detail"]["bank_payments"]] == [bank.id]


# 4, 5, 6. API guards

def test_a_payment_name_cannot_be_blank(client, db_session):
    party = db_session.query(PaymentType).filter(PaymentType.key == "party_money").one()
    for label in ("", "   "):
        assert client.patch(f"/payment-types/{party.id}", json={"label": label}).status_code == 422
        assert client.post("/payment-types/", json={"key": "blank", "label": label}).status_code == 422


def test_a_copy_waiting_for_review_cannot_be_linked(client, db_session):
    term = _make_term(db_session)
    student, enrollment = _enrol(client, term)
    _record(client, student, enrollment, 2000, payment_type="school_fee")
    copy = _bank_credit(db_session)
    copy.duplicate_of_id = db_session.query(StudentPayment).one().transaction_id
    db_session.commit()

    resp = client.post(f"/students/{student['id']}/payments", json={
        "enrollment_id": enrollment["id"], "transaction_id": copy.id, "payment_type": "school_fee"})

    assert resp.status_code == 400 and "Duplicates" in resp.json()["detail"]


def test_many_names_without_letters_still_get_keys(client, db_session):
    term = _make_term(db_session)
    db_session.add_all([PaymentType(key="payment" if n == 1 else f"payment_{n}", label=f"#{n}") for n in range(1, 100)])
    db_session.commit()
    assert _fee(client, term, "₦₦", 500)["payment_type"] == "payment_100"


def test_names_that_already_clash_can_still_be_switched_off(client, db_session):
    db_session.add_all([PaymentType(key="termly_a", label="Termly Fees"), PaymentType(key="termly_b", label="Termly Fees")])
    db_session.commit()
    second = db_session.query(PaymentType).filter(PaymentType.key == "termly_b").one()

    resp = client.patch(f"/payment-types/{second.id}", json={"label": "Termly Fees", "is_active": False})

    assert resp.status_code == 200, resp.text
