"""Creating a payment adds its name to the list of payment names (payment types)."""
from tests.test_charges_api import _enrol
from tests.test_students_api import _make_term


def _new(client, term, name, **extra):
    resp = client.post("/charges/", json={"name": name, "amount": 500, "term_id": term.id, "class_code": "N1", **extra})
    assert resp.status_code == 201, resp.text
    return resp.json()


def _names(client):
    return {t["label"]: t for t in client.get("/payment-types/").json()}


def test_a_new_name_becomes_an_active_payment_type(client, db_session):
    term = _make_term(db_session)
    charge = _new(client, term, "Excursion to Abuja")
    saved = _names(client)["Excursion to Abuja"]
    assert saved["is_active"] and saved["key"] == charge["payment_type"] == "excursion_to_abuja"


def test_an_existing_name_is_reused_whatever_its_case(client, db_session):
    term = _make_term(db_session)
    before = len(_names(client))
    assert _new(client, term, "  school FEE ")["payment_type"] == "school_fee"
    assert len(_names(client)) == before


def test_a_name_can_be_left_inactive_and_using_it_again_activates_it(client, db_session):
    term = _make_term(db_session)
    _new(client, term, "One off", active=False)
    assert _names(client)["One off"]["is_active"] is False
    _new(client, term, "One off")
    assert _names(client)["One off"]["is_active"] is True


def test_names_that_shorten_to_the_same_key_stay_separate(client, db_session):
    term = _make_term(db_session)
    first = _new(client, term, "Inter house sports competition fee A")
    second = _new(client, term, "Inter house sports competition fee B")
    assert first["payment_type"] != second["payment_type"]
    assert max(len(first["payment_type"]), len(second["payment_type"])) <= 30
    assert _new(client, term, "₦₦")["payment_type"]


def test_payments_added_from_a_class_take_their_name_the_same_way(client, db_session):
    term = _make_term(db_session)
    _enrol(client, term)
    klass = next(c for c in client.get("/classes/").json() if c["code"] == "N1")
    resp = client.patch(f"/classes/{klass['id']}", json={
        "name": klass["name"], "is_active": True, "term_id": term.id,
        "add_charges": [{"name": "Lab Fee", "amount": 700}]})
    assert resp.status_code == 200, resp.text
    assert _names(client)["Lab Fee"]["key"] == "lab_fee"


def _rename(client, label, new):
    saved = _names(client)[label]
    assert client.patch(f"/payment-types/{saved['id']}", json={"label": new, "is_active": True}).status_code == 200


def test_the_list_says_which_names_payments_use(client, db_session):
    term = _make_term(db_session)
    _new(client, term, "School Fee")
    names = _names(client)
    assert names["School Fee"]["used_names"] == ["School Fee"]
    assert names["Party Money"]["used_names"] == []


def test_a_payments_name_is_reused_even_if_the_saved_name_differs(client, db_session):
    term = _make_term(db_session)
    _new(client, term, "School Fee")
    _rename(client, "School Fee", "Termly Fees")
    before = len(client.get("/payment-types/").json())
    assert _new(client, term, "school fees")["payment_type"] == "school_fee"
    assert len(client.get("/payment-types/").json()) == before
