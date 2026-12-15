"""Money from the school itself, or from a name in OWN_SENDER_NAMES (the
director), is an internal transfer unless the narration says it is a loan."""
import pytest

from models import BankAccount, SchoolProfile

FROM_MONIE = "Transfer from MARVELLOUS LITE SCHOOLS LTD - | MONIE POINT | 624****906 | AT139_TRF"


def _suggestions(client, *descriptions) -> dict:
    csv = "Date,Description,Debit,Credit\n" + "".join(
        f'2026-09-0{n},"{d}",,1000\n' for n, d in enumerate(descriptions, 1))
    resp = client.post("/bank-statements", data={"bank_name": "opay"},
                       files={"file": ("s.csv", csv.encode(), "text/csv")})
    assert resp.status_code == 201, resp.text
    rows = client.get(f"/bank-statements/{resp.json()['id']}/transactions").json()
    return {r["description"]: (r["suggested_category"], r["suggested_type"]) for r in rows}


def _register(db_session, holder=None, school=None):
    db_session.add(BankAccount(bank_name="Moniepoint", account_holder_name=holder))
    if school:
        db_session.add(SchoolProfile(id=1, name=school, country="Nigeria"))
    db_session.commit()


@pytest.mark.parametrize("names", [{"holder": "MARVELLOUS LITE SCHOOLS LTD"},
                                   {"school": "Marvellous Lite Schools"}])
def test_money_from_the_other_registered_account_is_a_transfer(client, db_session, names):
    _register(db_session, **names)

    assert _suggestions(client, FROM_MONIE)[FROM_MONIE] == ("Internal Transfer", "transfer")


def test_a_loan_from_the_other_account_stays_a_loan(client, db_session):
    _register(db_session, holder="MARVELLOUS LITE SCHOOLS LTD")
    loan = FROM_MONIE + " | loan"

    assert _suggestions(client, loan)[loan] == ("Loans", "income")


def test_the_schools_own_money_is_a_transfer_through_any_bank(client, db_session):
    _register(db_session, holder="MARVELLOUS LITE SCHOOLS LTD")
    via_opay = "Transfer from MARVELLOUS LITE SCHOOLS LTD - | OPay | 955****234"

    assert _suggestions(client, via_opay)[via_opay] == ("Internal Transfer", "transfer")


def test_parents_paying_the_school_are_still_income(client, db_session):
    _register(db_session, holder="MARVELLOUS LITE SCHOOLS LTD")
    parent = "Transfer from ALIMOT ANISHERE | MONIE POINT | 704****517 | fees"
    to_school = "Transfer from JANE DOE TO MARVELLOUS LITE SCHOOLS LTD | OPay | 704****000"

    got = _suggestions(client, parent, to_school)

    assert got[parent][1] == "income" and got[to_school][1] == "income"


def test_money_from_a_listed_sender_is_a_transfer_unless_a_loan(client, monkeypatch):
    monkeypatch.setenv("OWN_SENDER_NAMES", "Jane Director Doe, Someone Else")
    plain = "Transfer from JANE DIRECTOR DOE | OPay | 955****234"
    loan = "Transfer from JANE DIRECTOR DOE | PalmPay | 704****037 | loan from director"

    got = _suggestions(client, plain, loan)

    assert got[plain] == ("Internal Transfer", "transfer")
    assert got[loan] == ("Loans", "income")


def test_paying_a_listed_sender_is_still_an_expense(client, monkeypatch):
    monkeypatch.setenv("OWN_SENDER_NAMES", "Jane Director Doe")
    out = "Transfer to JANE DIRECTOR DOE | OPay | 955****234 | September payment"
    csv = f'Date,Description,Debit,Credit\n2026-09-01,"{out}",1000,\n'

    resp = client.post("/bank-statements", data={"bank_name": "opay"},
                       files={"file": ("s.csv", csv.encode(), "text/csv")})

    rows = client.get(f"/bank-statements/{resp.json()['id']}/transactions").json()
    assert rows[0]["suggested_type"] == "expense"


def _sent(client, description) -> tuple:
    csv = f'Date,Description,Debit,Credit\n2026-09-01,"{description}",1000,\n'
    resp = client.post("/bank-statements", data={"bank_name": "opay"},
                       files={"file": ("s.csv", csv.encode(), "text/csv")})
    row = client.get(f"/bank-statements/{resp.json()['id']}/transactions").json()[0]
    return row["suggested_category"], row["suggested_type"]


TO_SCHOOL = "Transfer to MARVELLOUS LITE SCHOOLS LTD - | {bank} | {number} | transfer to own account"


@pytest.mark.parametrize("stored_number, bank, number, kind", [
    ("7044000111", "MONIE POINT", "7044000111", "transfer"),   # the registered account
    ("7044000111", "MONIE POINT", "704****111", "transfer"),   # same, masked
    ("7044000111", "MONIE POINT", "7044999999", "expense"),    # same bank, other account
    (None, "MONIE POINT", "7044999999", "transfer"),           # no number on file: go by bank
    (None, "PalmPay", "7044999999", "expense"),                # no account there
])
def test_money_sent_to_our_name_is_a_transfer_only_to_a_registered_account(
        client, db_session, stored_number, bank, number, kind):
    db_session.add(BankAccount(bank_name="Moniepoint", account_number=stored_number,
                               account_holder_name="MARVELLOUS LITE SCHOOLS LTD"))
    db_session.commit()

    category, got = _sent(client, TO_SCHOOL.format(bank=bank, number=number))

    assert got == kind
    assert (category == "Internal Transfer") == (kind == "transfer")
