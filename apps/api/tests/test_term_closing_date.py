"""Money dated after a term's closing date belongs to the next term."""
from datetime import date

from models import Term
from routers.transactions import get_summary
from utils.terms import accounting_period


def _create(client, name, start, end, closing=None):
    body = {"name": name, "start_date": start, "end_date": end}
    if closing:
        body["closing_date"] = closing
    return client.post("/terms/", json=body)


def _periods(client):
    return {t["name"]: (t["period_start"], t["period_end"]) for t in client.get("/terms/").json()}


def test_the_next_term_starts_the_day_after_the_previous_one_closes(client):
    assert _create(client, "First", "2026-09-07", "2026-12-11", "2026-12-18").status_code == 201
    assert _create(client, "Second", "2027-01-11", "2027-04-02").status_code == 201

    assert _periods(client) == {
        "First": ("2026-09-07", "2026-12-18"),
        "Second": ("2026-12-19", "2027-04-02"),
    }


def test_without_a_closing_date_the_books_close_on_the_end_date(client):
    created = _create(client, "First", "2026-09-07", "2026-12-11").json()
    _create(client, "Second", "2027-01-11", "2027-04-02")

    assert created["closing_date"] is None and created["period_end"] == "2026-12-11"
    assert _periods(client)["Second"][0] == "2026-12-12"


def test_an_overlapping_range_keeps_its_own_start(client):
    _create(client, "Whole year", "2026-09-07", "2027-07-23")
    _create(client, "First", "2026-09-08", "2026-12-11")

    assert _periods(client)["First"] == ("2026-09-08", "2026-12-11")


def test_closing_dates_must_stay_in_term_order(client):
    first = _create(client, "First", "2026-09-07", "2026-12-11", "2026-12-18").json()
    _create(client, "Second", "2027-01-11", "2027-04-02")

    assert _create(client, "Bad", "2027-04-20", "2027-07-20", "2027-04-10").status_code == 422
    assert _create(client, "Bad", "2027-04-20", "2027-07-20", "2027-04-02").status_code == 422
    too_late = client.put(f"/terms/{first['id']}", json={
        "name": "First", "start_date": "2026-09-07", "end_date": "2026-12-11", "closing_date": "2027-04-02",
    })
    assert too_late.status_code == 422
    cleared = client.put(f"/terms/{first['id']}", json={
        "name": "First", "start_date": "2026-09-07", "end_date": "2026-12-11", "closing_date": None,
    })
    assert cleared.status_code == 200 and cleared.json()["period_end"] == "2026-12-11"


def test_term_totals_move_late_income_and_expenses_to_the_next_term(client, db_session):
    _create(client, "First", "2026-09-07", "2026-12-11", "2026-12-18")
    _create(client, "Second", "2027-01-11", "2027-04-02")
    for kind, amount, day in [
        ("income", 100, "2026-12-18"),   # closing day itself
        ("income", 30, "2026-12-19"),
        ("expense", 7, "2026-12-30"),
    ]:
        assert client.post("/transactions", json={
            "type": kind, "amount": amount, "currency": "NGN", "category": "Other",
            "description": "t", "date": day,
        }).status_code == 201

    totals = {}
    for term in db_session.query(Term).all():
        start, end = accounting_period(db_session, term)
        summary = get_summary(start_date=start, end_date=end, bank=None, vendor=None, db=db_session)
        totals[term.name] = (summary.total_income, summary.total_expenses)

    assert totals == {"First": (100, 0), "Second": (30, 7)}


def test_the_ai_summary_uses_the_same_cut_off(client, db_session, monkeypatch):
    import routers.transactions as transactions_module
    seen = {}

    def fake_forecast(term, summary, db):
        seen["income"] = summary.total_income
        raise RuntimeError("stop before the model is called")

    _create(client, "First", "2026-09-07", "2026-12-11", "2026-12-18")
    second = _create(client, "Second", "2027-01-11", "2027-04-02").json()
    client.post("/transactions", json={
        "type": "income", "amount": 30, "currency": "NGN", "category": "Other",
        "description": "t", "date": "2026-12-19",
    })
    monkeypatch.setattr(transactions_module, "_build_term_forecast", fake_forecast)
    try:
        client.get("/transactions/ai-summary", params={"term_id": second["id"]})
    except RuntimeError:
        pass

    assert seen == {"income": 30}
    assert date.fromisoformat(second["period_start"]) == date(2026, 12, 19)


def test_an_overlapping_range_does_not_block_closing_dates(client):
    year = _create(client, "Whole year", "2026-09-07", "2027-07-23").json()

    first = _create(client, "First", "2026-09-08", "2026-12-11", "2026-12-18")
    assert first.status_code == 201, first.text
    edited = client.put(f"/terms/{year['id']}", json={
        "name": "Whole year", "start_date": "2026-09-07", "end_date": "2027-07-23", "closing_date": "2027-07-30",
    })
    assert edited.status_code == 200, edited.text
