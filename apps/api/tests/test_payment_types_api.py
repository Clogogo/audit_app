"""Tests for the Payment Types CRUD API — the categories a payment belongs
to. Reuses the "transactions" permission."""


def test_payment_types_are_pre_seeded(client):
    resp = client.get("/payment-types/")
    assert resp.status_code == 200, resp.text
    keys = {p["key"] for p in resp.json()}
    assert {"school_fee", "lesson_fee", "party_money", "book_money"} <= keys


def test_create_payment_type(client):
    resp = client.post("/payment-types/", json={"key": "excursion_fee", "label": "Excursion Fee"})
    assert resp.status_code == 201, resp.text
    body = resp.json()
    assert body["key"] == "excursion_fee"
    assert body["is_active"] is True


def test_create_payment_type_rejects_duplicate_key(client):
    client.post("/payment-types/", json={"key": "excursion_fee", "label": "Excursion Fee"})
    resp = client.post("/payment-types/", json={"key": "excursion_fee", "label": "Duplicate"})
    assert resp.status_code == 400, resp.text


def test_update_payment_type_label_and_active(client):
    created = client.post("/payment-types/", json={"key": "excursion_fee", "label": "Excursion Fee"}).json()
    resp = client.patch(f"/payment-types/{created['id']}", json={"label": "School Trip Fee", "is_active": True})
    assert resp.status_code == 200, resp.text
    assert resp.json()["label"] == "School Trip Fee"
