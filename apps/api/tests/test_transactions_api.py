"""CRUD round-trip tests for /transactions, including a regression test for
the reported bug where editing a transaction's category zeroed its amount.
"""


def _create(client, **overrides):
    payload = {
        "type": "expense",
        "amount": 5000.0,
        "currency": "NGN",
        "category": "Fuel Expenses",
        "description": "Test transaction",
        "date": "2026-01-15",
        **overrides,
    }
    resp = client.post("/transactions", json=payload)
    assert resp.status_code == 201, resp.text
    return resp.json()


def test_create_expense_and_income_transactions(client):
    expense = _create(client, type="expense", amount=1200.0, category="Bank Charges")
    income = _create(client, type="income", amount=50000.0, category="School Fees")

    assert expense["amount"] == 1200.0
    assert expense["type"] == "expense"
    assert income["amount"] == 50000.0
    assert income["type"] == "income"


def test_list_and_filter_by_type(client):
    _create(client, type="expense", amount=100.0)
    _create(client, type="income", amount=200.0)

    resp = client.get("/transactions", params={"type": "income"})
    assert resp.status_code == 200
    body = resp.json()
    assert body["total"] == 1
    assert body["items"][0]["type"] == "income"


def test_updating_only_category_does_not_change_amount(client):
    """Regression test: PUT with just {category: ...} must leave amount alone."""
    tx = _create(client, amount=7500.5, category="Fuel Expenses")

    resp = client.put(f"/transactions/{tx['id']}", json={"category": "Repairs and Maintenance"})
    assert resp.status_code == 200, resp.text
    updated = resp.json()

    assert updated["category"] == "Repairs and Maintenance"
    assert updated["amount"] == 7500.5


def test_update_can_still_change_amount_explicitly(client):
    tx = _create(client, amount=100.0)

    resp = client.put(f"/transactions/{tx['id']}", json={"amount": 250.0})
    assert resp.status_code == 200
    assert resp.json()["amount"] == 250.0


def test_delete_transaction(client):
    tx = _create(client)

    resp = client.delete(f"/transactions/{tx['id']}")
    assert resp.status_code == 200

    resp = client.get("/transactions", params={"type": tx["type"]})
    assert all(item["id"] != tx["id"] for item in resp.json()["items"])


def test_splitting_a_payroll_linked_parent_moves_payroll_to_the_salary_line(client, db_session):
    from datetime import date
    from models import PayrollEntry, Staff, Transaction

    staff = Staff(full_name="Ada Obi", monthly_gross=50000.0, is_active=True)
    db_session.add(staff)
    parent = Transaction(
        type="expense", amount=50018.6, currency="NGN", category="Salary and Wages",
        description="January payment to Ada Obi", date=date(2026, 1, 30), vendor="ADA OBI",
    )
    db_session.add(parent)
    db_session.flush()
    entry = PayrollEntry(
        staff_id=staff.id, period_year=2026, period_month=1,
        gross_salary=50000.0, net_salary=50000.0, is_paid=True, transaction_id=parent.id,
    )
    db_session.add(entry)
    db_session.commit()

    resp = client.put(f"/transactions/{parent.id}/splits", json={"lines": [
        {"amount": 50000.0, "category": "Salary and Wages", "description": "January salary to Ada Obi", "vendor": "ADA OBI"},
        {"amount": 18.6, "category": "Bank Charges", "description": "Bank transfer charge"},
    ]})

    assert resp.status_code == 200, resp.text
    salary_line = next(line for line in resp.json()["split_lines"] if line["category"] == "Salary and Wages")
    db_session.refresh(entry)
    assert entry.transaction_id == salary_line["id"]


def test_summary_leaves_internal_transfers_out_of_income_and_expense_but_keeps_the_balance(client, db_session):
    from datetime import date
    from models import Transaction
    def add(type_, amount, category):
        db_session.add(Transaction(type=type_, amount=amount, currency="NGN", category=category, description="d", date=date(2026, 8, 1), vendor="V"))
    add("income", 1000, "School Fees")
    add("expense", 300, "Telephone")
    add("income", 500, "Internal Transfer")    # money arriving from the school's other account
    add("expense", 200, "Internal Transfer")
    db_session.commit()
    s = client.get("/transactions/summary").json()
    assert (s["total_income"], s["total_expenses"]) == (1000.0, 300.0)
    assert "Internal Transfer" not in s["income_by_category"] and "Internal Transfer" not in s["expense_by_category"]
    assert s["monthly"][0]["income"] == 1000.0
    assert s["balance"] == 1000.0 - 300.0 + 500.0 - 200.0   # the balance still counts every movement


def test_suspense_refunds_payable_is_not_income_or_expense_and_maps_to_a_liability(client, db_session):
    from datetime import date
    from models import Transaction
    from utils.account_suggestions import suggest_account
    for type_, amount in (("income", 700), ("expense", 200), ("income", 1000)):
        category = "School Fees" if amount == 1000 else "Suspense / Refunds payable"
        db_session.add(Transaction(type=type_, amount=amount, currency="NGN", category=category, description="d", date=date(2026, 8, 1), vendor="V"))
    db_session.commit()
    s = client.get("/transactions/summary").json()
    assert (s["total_income"], s["total_expenses"]) == (1000.0, 0.0)
    assert s["balance"] == 1000.0 + 700.0 - 200.0   # the cash still moved
    assert suggest_account("Suspense / Refunds payable", "income") == suggest_account("Suspense / Refunds payable", "expense") == "2.2.4.4"
