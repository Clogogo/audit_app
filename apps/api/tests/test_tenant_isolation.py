"""Two schools in one database: neither may see or change the other's records.

Real tokens and the real auth dependency, so X-School-ID and membership checks
are exercised exactly as in production.
"""
from datetime import date

import pytest
from fastapi.testclient import TestClient

from database import (
    SessionLocal, _seed_bonus_types, _seed_classes, _seed_default_memberships,
    _seed_payment_types,
)
from main import app
from models import (
    AccountMapping, Asset, BankAccount, BankStatement, BankTransaction, ChartAccount, Family, InventoryItem, Permission, Role,
    School, SchoolLoan, SchoolMembership, SchoolProfile, Staff, StaffLoan, Student, Term,
    Transaction, User,
)
from utils.auth import create_access_token, hash_password, token_claims
from utils.school_names import normalize_school_name
from tests.test_payment_checklist import _payment, _upload

SECRET = "ALPHA-SECRET"


def _school(school_id: int, name: str) -> None:
    with SessionLocal() as db:
        if db.get(School, school_id) is None:
            db.add(School(id=school_id, name=name, normalized_name=normalize_school_name(name), slug=name.lower()))
            db.commit()


def _admin(school_id: int, email: str) -> dict:
    """An active administrator of one school; returns that person's request headers."""
    with SessionLocal() as db:
        db.info["school_id"] = school_id
        role = db.query(Role).filter(Role.name == "Admin").first()
        if role is None:
            role = Role(name="Admin", is_system=True, permissions=db.query(Permission).all())
            db.add(role)
            db.flush()
        user = User(email=email, hashed_password=hash_password("password-123456"), is_active=True, role_id=role.id)
        db.add(user)
        db.flush()
        db.add(SchoolMembership(school_id=school_id, user_id=user.id, role_id=role.id))
        db.commit()
        token = create_access_token(token_claims(user))
    return {"Authorization": f"Bearer {token}", "X-School-ID": str(school_id)}


def _alpha_records() -> dict[str, int]:
    """One record of each main kind in school 1, all carrying SECRET."""
    with SessionLocal() as db:
        db.info["school_id"] = 1
        rows = {
            "tx": Transaction(type="income", amount=987654.0, category=SECRET, description=SECRET,
                              date=date(2026, 3, 1), vendor=SECRET, bank=SECRET),
            "account": BankAccount(bank_name=SECRET),
            "staff": Staff(full_name=SECRET),
            "student": Student(name=SECRET),
            "item": InventoryItem(name=SECRET, category=SECRET),
            "family": Family(name=SECRET, prefix="ZZ"),
            "asset": Asset(name=SECRET, category=SECRET, purchase_date=date(2026, 1, 1), purchase_cost=5.0),
            "term": Term(name=SECRET, start_date=date(2026, 1, 1), end_date=date(2026, 4, 1)),
            "staff_loan": StaffLoan(employee_name=SECRET, loan_amount=100.0, deduction_start=date(2026, 1, 1)),
            "school_loan": SchoolLoan(lender_name=SECRET, loan_amount=100.0, collected_date=date(2026, 1, 1)),
            "profile": SchoolProfile(name=SECRET),
            "chart": ChartAccount(code="4.1", name=SECRET, category="Income", statement_section="Income",
                                  normal_balance="Credit"),
            "mapping": AccountMapping(category=SECRET, tx_type="income", account_code="4.1"),
        }
        db.add_all(rows.values())
        db.flush()
        rows["statement"] = BankStatement(bank_name=SECRET, file_type="csv", bank_account_id=rows["account"].id)
        db.add(rows["statement"])
        db.flush()
        db.add(BankTransaction(statement_id=rows["statement"].id, date=date(2026, 3, 1), description=SECRET,
                               amount=987654.0, transaction_type="credit"))
        db.commit()
        return {key: row.id for key, row in rows.items()}


@pytest.fixture
def two_schools():
    _school(1, "MLS")
    _school(2, "Bravo")
    _seed_bonus_types(2)
    _seed_classes(2)
    _seed_payment_types(2)
    alpha = _admin(1, "admin@alpha.example")
    bravo = _admin(2, "admin@bravo.example")
    yield alpha, bravo, _alpha_records()
    with SessionLocal() as db:
        db.info["school_id"] = None
        db.query(ChartAccount).delete()
        db.commit()


PATH_IDS = {
    "stmt_id": "statement", "account_id": "account", "loan_id": "staff_loan", "student_id": "student",
    "term_id": "term", "slug": "income-statement",
}
QUERY = {
    "start_date": "2026-01-01", "end_date": "2026-12-31", "as_at": "2026-12-31",
    "year": 2026, "month": 3, "account": "4.1", "term_id": 1,
}


def _get_paths(ids: dict[str, int]) -> list[tuple[str, dict]]:
    """Every GET route, pointed at school 1's records, with its required query values."""
    found = []
    for path, operations in app.openapi()["paths"].items():
        # AI summaries call the model service; the system log belongs to the application owner
        if "get" not in operations or path == "/system-log" or path.endswith("ai-summary"):
            continue
        for name, key in PATH_IDS.items():
            value = ids.get(key, key)
            if path.startswith("/school-loans") and name == "loan_id":
                value = ids["school_loan"]
            path = path.replace("{%s}" % name, str(value))
        required = [p["name"] for p in operations["get"].get("parameters", [])
                    if p.get("required") and p["in"] == "query"]
        params = {name: QUERY[name] for name in required}
        if "term_id" in params:
            params["term_id"] = ids["term"]
        found.append((path, params))
    return found


def test_no_get_route_shows_another_schools_records(two_schools):
    alpha, bravo, ids = two_schools
    client = TestClient(app, raise_server_exceptions=False)
    # school 1 first, so anything cached for it is in place when school 2 asks
    shown_to_owner = [path for path, params in _get_paths(ids)
                      if SECRET.encode() in client.get(path, params=params, headers=alpha).content]

    leaks = [path for path, params in _get_paths(ids)
             if SECRET.encode() in client.get(path, params=params, headers=bravo).content]

    assert len(shown_to_owner) >= 25, "the sweep no longer reaches enough records to mean anything"
    assert leaks == []


def test_financial_statements_are_not_cached_across_schools(two_schools):
    alpha, bravo, _ = two_schools
    client = TestClient(app)
    url = "/financial-statements/computed"
    params = {"start_date": "2026-01-01", "end_date": "2026-12-31", "company": "Same Name"}

    first = client.get(url, params=params, headers=alpha)
    second = client.get(url, params=params, headers=bravo)

    assert first.status_code == 200, first.text
    assert "987654" in first.text
    assert "987654" not in second.text


def test_another_schools_header_is_refused(two_schools):
    alpha, bravo, _ = two_schools
    response = TestClient(app).get("/transactions", headers={**bravo, "X-School-ID": "1"})
    assert response.status_code == 403


@pytest.mark.parametrize("method, path, key, body", [
    ("put", "/transactions/{}", "tx", {"description": "changed"}),
    ("delete", "/transactions/{}", "tx", None),
    ("delete", "/bank-accounts/{}", "account", None),
    ("delete", "/families/{}", "family", None),
])
def test_cannot_change_another_schools_record(two_schools, method, path, key, body):
    _, bravo, ids = two_schools
    response = TestClient(app).request(method, path.format(ids[key]), headers=bravo, json=body)
    assert response.status_code == 404, response.text


def test_importing_a_chart_leaves_the_other_schools_chart_alone(two_schools):
    alpha, bravo, _ = two_schools
    client = TestClient(app)

    response = client.post("/accounting/chart/import", headers=bravo)

    assert response.status_code == 200, response.text
    names = [a["name"] for a in client.get("/accounting/chart", headers=alpha).json()["accounts"]]
    assert names == [SECRET]


def test_restart_does_not_add_another_schools_users_to_school_1(two_schools):
    _seed_default_memberships()   # what every startup runs

    with SessionLocal() as db:
        db.info["school_id"] = None
        user = db.query(User).filter(User.email == "admin@bravo.example").one()
        schools = [m.school_id for m in db.query(SchoolMembership).filter_by(user_id=user.id)]
    assert schools == [2]


def test_another_school_cannot_see_or_change_receipts(two_schools):
    alpha, bravo, _ = two_schools
    client = TestClient(app)
    client.headers.update(alpha)
    with SessionLocal() as db:
        db.info["school_id"] = 1
        payment_id, _ = _payment(client, db, name="Alpha Pupil")
    assert _upload(client, payment_id).status_code == 200

    client.headers.update(bravo)

    assert "Alpha Pupil" not in client.get("/payment-checklist").text
    assert client.get(f"/payment-checklist/{payment_id}/receipt").status_code == 404
    assert _upload(client, payment_id, "999999").status_code == 404

