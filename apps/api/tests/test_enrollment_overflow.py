"""Money over one fee moves on to the student's next unpaid fee."""
from tests.test_charges_api import _charge, _enrol, _record, _roster
from tests.test_enrollment_review_fixes import _auto_match, _bank_credit
from tests.test_students_api import _make_term


def _two_fees(client, db):
    term = _make_term(db)
    student, enrollment = _enrol(client, term)
    first = _charge(client, term, amount=10000, payment_type="lesson_fee", class_code="N1").json()
    second = _charge(client, term, amount=20000, payment_type="school_fee", class_code="N1").json()
    return term, student, enrollment, first, second


def _paid(client, term):
    row = _roster(client, term)["Jane Doe"]
    return {c["id"]: c["paid"] for c in row["charges"]}, row


def test_extra_money_recorded_on_one_fee_pays_the_next_unpaid_fee(client, db_session):
    term, student, enrollment, first, second = _two_fees(client, db_session)

    assert _record(client, student, enrollment, 17000, charge_id=first["id"], payment_type=None).status_code == 201

    paid, row = _paid(client, term)
    assert paid == {first["id"]: 10000, second["id"]: 7000}
    assert row["amount_paid"] == 17000


def test_money_beyond_every_fee_stays_as_extra(client, db_session):
    term, student, enrollment, first, second = _two_fees(client, db_session)

    _record(client, student, enrollment, 35000, charge_id=first["id"], payment_type=None)

    paid, row = _paid(client, term)
    assert paid == {first["id"]: 10000, second["id"]: 20000}
    assert row["amount_paid"] == 35000


def test_a_fee_paid_directly_is_not_taken_by_another_fees_extra(client, db_session):
    term, student, enrollment, first, second = _two_fees(client, db_session)

    _record(client, student, enrollment, 15000, charge_id=first["id"], payment_type=None)
    _record(client, student, enrollment, 20000, charge_id=second["id"], payment_type=None)

    paid, _ = _paid(client, term)
    assert paid == {first["id"]: 10000, second["id"]: 20000}


def _labels(client, term):
    return [r["label"] for r in _roster(client, term)["Jane Doe"]["receipts"]]


def test_a_receipt_names_the_fee_the_money_paid_not_the_guess(client, db_session):
    term = _make_term(db_session)
    _, enrollment = _enrol(client, term)
    _charge(client, term, amount=2000, payment_type="lesson_fee", class_code="N1")
    _bank_credit(db_session, description=enrollment["payment_reference"])  # guessed as a school fee

    _auto_match(client)

    assert _labels(client, term) == ["Excursion"]  # the name _charge gives every fee


def test_a_receipt_split_over_fees_shows_each_share(client, db_session):
    term, student, enrollment, first, _ = _two_fees(client, db_session)

    _record(client, student, enrollment, 17000, charge_id=first["id"], payment_type=None)

    assert _labels(client, term) == ["Excursion ₦10,000 + Excursion ₦7,000"]


def test_a_receipt_no_fee_needed_says_so(client, db_session):
    term, student, enrollment, first, second = _two_fees(client, db_session)
    _record(client, student, enrollment, 30000, charge_id=first["id"], payment_type=None)
    _record(client, student, enrollment, 500, payment_type="lesson_fee")

    assert _labels(client, term)[1] == "Credit: kept for later fees"


def _listed(client, term, charge_id):
    return next(c for c in client.get("/charges/", params={"term_id": term.id}).json() if c["id"] == charge_id)


def test_a_fee_holding_only_extra_money_can_still_be_deleted(client, db_session):
    term, student, enrollment, first, second = _two_fees(client, db_session)
    _record(client, student, enrollment, 12000, charge_id=first["id"], payment_type=None)

    assert _listed(client, term, first["id"])["removable"] is False
    assert _listed(client, term, second["id"])["removable"] is True
    assert client.delete(f"/charges/{second['id']}").status_code == 204
    paid, row = _paid(client, term)
    assert paid == {first["id"]: 10000} and row["amount_paid"] == 12000


def test_kobo_amounts_leave_no_crumbs_on_another_fee(client, db_session):
    term = _make_term(db_session)
    student, enrollment = _enrol(client, term)
    first = _charge(client, term, amount=1000.30, payment_type="lesson_fee", class_code="N1").json()
    second = _charge(client, term, amount=20000, payment_type="school_fee", class_code="N1").json()

    for amount in (1000.10, 0.20):
        _record(client, student, enrollment, amount, charge_id=first["id"], payment_type=None)

    paid, _ = _paid(client, term)
    assert paid == {first["id"]: 1000.30, second["id"]: 0}
    assert _labels(client, term) == ["Excursion", "Excursion"]
