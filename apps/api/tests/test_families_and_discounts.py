"""Discounts, balances carried between terms, and families."""
from datetime import date

from models import Enrollment, Term, Transaction
from tests.test_charges_api import _charge, _enrol, _record, _roster
from tests.test_enrollment_review_fixes import _auto_match, _bank_credit
from tests.test_students_api import _make_term
from utils.hand_recorded import belongs_to_other


def _second_term(db):
    term = Term(name="Third Term", term_number=3, academic_year=2026,
                start_date=date(2027, 4, 1), end_date=date(2027, 7, 1))
    db.add(term)
    db.commit()
    db.refresh(term)
    return term


def _fee(client, term, amount, name="School Fee", payment_type="school_fee", class_code="N1"):
    return client.post("/charges/", json={
        "name": name, "amount": amount, "payment_type": payment_type, "term_id": term.id, "class_code": class_code,
    }).json()


def _discount(client, enrollment, kind, value, *fees):
    return client.put(f"/students/enrollments/{enrollment['id']}/discount", json={
        "discount": {"type": kind, "value": value, "charge_ids": [f["id"] for f in fees]} if kind else None})


def _dues(row):
    return [(c["amount"], c["paid"]) for c in row["charges"]]


# discounts

def test_a_percentage_discount_reduces_only_the_ticked_fees(client, db_session):
    term = _make_term(db_session)
    _, enrollment = _enrol(client, term)
    school = _fee(client, term, 10000)
    _fee(client, term, 2000, "Party", "party_money")

    assert _discount(client, enrollment, "percent", 25, school).status_code == 200

    row = _roster(client, term)["Jane Doe"]
    assert _dues(row) == [(7500, 0), (2000, 0)]
    assert row["total_due"] == 9500 and row["charges"][0]["full_amount"] == 10000


def test_a_fixed_discount_comes_off_once_school_fee_first(client, db_session):
    term = _make_term(db_session)
    _, enrollment = _enrol(client, term)
    party = _fee(client, term, 2000, "Party", "party_money")
    school = _fee(client, term, 10000)

    _discount(client, enrollment, "fixed", 11000, party, school)

    assert _dues(_roster(client, term)["Jane Doe"]) == [(1000, 0), (0, 0)]


def test_no_discount_is_the_default_and_removes_a_discount(client, db_session):
    term = _make_term(db_session)
    _, enrollment = _enrol(client, term)
    school = _fee(client, term, 10000)
    assert _roster(client, term)["Jane Doe"]["discount"] is None

    _discount(client, enrollment, "percent", 100, school)
    _discount(client, enrollment, None, None)

    assert _dues(_roster(client, term)["Jane Doe"]) == [(10000, 0)]


def test_a_discount_over_a_hundred_percent_or_on_anothers_fee_is_refused(client, db_session):
    term = _make_term(db_session)
    _, enrollment = _enrol(client, term)
    other = _fee(client, term, 5000, class_code="P1")

    assert _discount(client, enrollment, "percent", 101, _fee(client, term, 100)).status_code == 422
    assert _discount(client, enrollment, "percent", 50, other).status_code == 400


# carried balances

def test_an_unpaid_balance_is_paid_before_the_new_terms_fees(client, db_session):
    first, third = _make_term(db_session), _second_term(db_session)
    student, enrol1 = _enrol(client, first)
    fee1 = _fee(client, first, 10000)
    _record(client, student, enrol1, 7000, charge_id=fee1["id"])
    enrol3 = client.post(f"/students/{student['id']}/enrollments", json={"term_id": third.id, "class_code": "N1"}).json()
    _fee(client, third, 10000)
    assert _roster(client, third)["Jane Doe"]["brought_forward"] == 3000

    _bank_credit(db_session, amount=4000, description=enrol3["payment_reference"])
    _auto_match(client)

    row = _roster(client, third)["Jane Doe"]
    assert row["brought_forward"] == 0 and _dues(row) == [(10000, 1000)]
    assert _dues(_roster(client, first)["Jane Doe"]) == [(10000, 10000)]


def test_money_above_the_fees_is_credit_for_the_next_term(client, db_session):
    first, third = _make_term(db_session), _second_term(db_session)
    student, enrol1 = _enrol(client, first)
    fee1 = _fee(client, first, 10000)
    _record(client, student, enrol1, 30000, charge_id=fee1["id"])
    assert _roster(client, first)["Jane Doe"]["credit"] == 20000

    client.post(f"/students/{student['id']}/enrollments", json={"term_id": third.id, "class_code": "N1"})
    _fee(client, third, 15000)

    row = _roster(client, third)["Jane Doe"]
    assert _dues(row) == [(15000, 15000)] and row["credit"] == 5000 and row["from_other_terms"] == 15000


# families

def _family(client, *students, name="Ogbu Family"):
    return client.post("/families/", json={"name": name, "student_ids": [s["id"] for s in students]})


def _two_children(client, db):
    term = _make_term(db)
    ada, enrol_a = _enrol(client, term, "Ada")
    bola, enrol_b = _enrol(client, term, "Bola")
    school = _fee(client, term, 10000)
    family = _family(client, ada, bola).json()
    return term, family, (ada, enrol_a), (bola, enrol_b), school


def _view(client, term, family):
    rows = client.get(f"/families/term/{term.id}").json()
    return next(f for f in rows if f["id"] == family["id"])


def _paid_each(view):
    return {m["student_name"]: m["paid"] for m in view["members"]}


def test_a_family_needs_two_students_each_in_one_family(client, db_session):
    _, family, (ada, _), _, _ = _two_children(client, db_session)
    chi, _ = _enrol(client, _make_term(db_session), "Chi")

    assert _family(client, chi).status_code == 422
    assert _family(client, ada, chi, name="Other").status_code == 400
    assert family["prefix"] == "OGB"


def test_family_money_clears_one_child_at_a_time(client, db_session):
    term, family, _, _, _ = _two_children(client, db_session)
    view = _view(client, term, family)
    assert view["total_due"] == 20000 and view["payment_reference"] == f"MLS/OGB/26-1{family['id']:02d}"
    _bank_credit(db_session, amount=14000, description=f"TRF {view['payment_reference']}")

    _auto_match(client)

    view = _view(client, term, family)
    assert _paid_each(view) == {"Ada": 10000, "Bola": 4000}
    assert view["paid"] == 14000 and view["owing"] == 6000 and len(view["receipts"]) == 1
    assert _roster(client, term)["Ada"]["receipts"] == []  # the money is the family's


def test_a_child_with_a_discount_is_paid_last(client, db_session):
    term, family, (_, enrol_a), _, school = _two_children(client, db_session)
    _discount(client, enrol_a, "percent", 50, school)

    resp = client.post(f"/families/{family['id']}/payments/record", json={
        "term_id": term.id, "amount": 12000, "date": "2026-09-20"})

    assert resp.status_code == 201, resp.text
    assert _paid_each(_view(client, term, family)) == {"Ada": 2000, "Bola": 10000}


def test_family_money_beyond_every_child_is_credit(client, db_session):
    term, family, _, _, _ = _two_children(client, db_session)

    client.post(f"/families/{family['id']}/payments/record", json={
        "term_id": term.id, "amount": 26000, "date": "2026-09-20"})

    view = _view(client, term, family)
    assert view["owing"] == 0 and view["credit"] == 6000


def test_family_money_can_be_undone_and_is_not_matched_twice(client, db_session):
    term, family, _, _, _ = _two_children(client, db_session)
    _bank_credit(db_session, amount=5000, description=_view(client, term, family)["payment_reference"])
    _auto_match(client)
    assert _auto_match(client)["matched"] == 0
    receipt = _view(client, term, family)["receipts"][0]

    assert client.delete(f"/students/payments/{receipt['id']}").status_code == 204

    assert _view(client, term, family)["paid"] == 0
    assert _auto_match(client)["matched"] == 0


def test_a_family_with_money_cannot_be_deleted(client, db_session):
    term, family, _, _, _ = _two_children(client, db_session)
    client.post(f"/families/{family['id']}/payments/record", json={
        "term_id": term.id, "amount": 100, "date": "2026-09-20"})

    assert client.delete(f"/families/{family['id']}").status_code == 400


def test_bank_money_without_the_code_can_be_given_to_the_family(client, db_session):
    term, family, _, _, _ = _two_children(client, db_session)
    tx = _bank_credit(db_session, amount=14000, description="TRF from parent")

    resp = client.post(f"/families/{family['id']}/payments", json={"term_id": term.id, "transaction_id": tx.id})

    assert resp.status_code == 201, resp.text
    assert _paid_each(_view(client, term, family)) == {"Ada": 10000, "Bola": 4000}


# the family is one payer for the double-entry checks

def _record_family(client, term, family, amount):
    return client.post(f"/families/{family['id']}/payments/record", json={
        "term_id": term.id, "amount": amount, "date": "2026-01-21"})


def test_a_family_record_is_not_counted_again_from_a_childs_code(client, db_session):
    term, family, _, _, _ = _two_children(client, db_session)
    _record_family(client, term, family, 5000)
    _bank_credit(db_session, amount=5000, description=_roster(client, term)["Bola"]["payment_reference"])

    assert _auto_match(client) == {"matched": 0, "checked": 1, "held_for_review": 1}
    assert _view(client, term, family)["paid"] == 5000


def test_a_childs_record_is_not_counted_again_from_the_family_code(client, db_session):
    term, family, _, (bola, enrol_b), _ = _two_children(client, db_session)
    assert _record(client, bola, enrol_b, 5000, payment_type="school_fee").status_code == 201
    _bank_credit(db_session, amount=5000, description=_view(client, term, family)["payment_reference"])

    assert _auto_match(client)["held_for_review"] == 1
    assert _view(client, term, family)["paid"] == 5000


def test_recording_is_refused_when_the_bank_has_it_under_a_relatives_code(client, db_session):
    term, family, (ada, enrol_a), _, _ = _two_children(client, db_session)
    _bank_credit(db_session, amount=5000, description=_roster(client, term)["Bola"]["payment_reference"])
    _bank_credit(db_session, amount=3000, description=_view(client, term, family)["payment_reference"])

    assert _record_family(client, term, family, 5000).status_code == 400
    assert _record(client, ada, enrol_a, 3000, payment_type="school_fee").status_code == 400


def test_a_sibling_paying_the_same_amount_by_their_own_code_is_still_matched(client, db_session):
    term, family, (ada, enrol_a), _, _ = _two_children(client, db_session)
    assert _record(client, ada, enrol_a, 5000, payment_type="school_fee").status_code == 201
    _bank_credit(db_session, amount=5000, description=_roster(client, term)["Bola"]["payment_reference"])

    assert _auto_match(client)["matched"] == 1


def test_an_undone_family_match_stays_undone_after_reordering(client, db_session):
    term, family, (ada, _), (bola, _), _ = _two_children(client, db_session)
    _bank_credit(db_session, amount=5000, description=_view(client, term, family)["payment_reference"])
    _auto_match(client)
    client.delete(f"/students/payments/{_view(client, term, family)['receipts'][0]['id']}")

    client.patch(f"/families/{family['id']}", json={"name": family["name"], "student_ids": [bola["id"], ada["id"]]})

    assert _auto_match(client)["matched"] == 0


def test_a_child_cannot_leave_a_family_once_it_has_money(client, db_session):
    term, family, (ada, _), (bola, _), _ = _two_children(client, db_session)
    chi, _ = _enrol(client, term, "Chi")
    _record_family(client, term, family, 100)

    def save(*students):
        return client.patch(f"/families/{family['id']}", json={
            "name": family["name"], "student_ids": [s["id"] for s in students]})

    assert save(ada, chi).status_code == 400
    assert save(bola, ada, chi).status_code == 200


def test_a_fee_with_a_discount_on_it_cannot_be_deleted(client, db_session):
    term, _, (_, enrol_a), _, school = _two_children(client, db_session)
    _discount(client, enrol_a, "percent", 50, school)

    resp = client.delete(f"/charges/{school['id']}")

    assert resp.status_code == 400 and "discount" in resp.json()["detail"]
    _discount(client, enrol_a, None, None)
    assert client.delete(f"/charges/{school['id']}").status_code == 204


def test_a_childs_bank_line_can_confirm_a_family_record(client, db_session):
    term, family, _, _, _ = _two_children(client, db_session)
    tx_id = _record_family(client, term, family, 5000).json()["transaction_id"]
    bola = db_session.get(Enrollment, _roster(client, term)["Bola"]["enrollment_id"])

    assert not belongs_to_other(db_session, db_session.get(Transaction, tx_id), bola)
