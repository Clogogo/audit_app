import pytest

from parsers.category_suggester import suggest_category_keyword


def test_loan_from_director_is_loans_not_school_fees():
    cat, typ = suggest_category_keyword(
        "Transfer from LUCKY CHIGOZIE OGOGO | Stanbic-ibtc Bank Plc | loan from director",
        "credit",
    )
    assert (cat, typ) == ("Loans", "income")


def test_plain_loan_credit_is_loans_not_school_fees():
    cat, typ = suggest_category_keyword(
        "Transfer from LUCKY CHIGOZIE OGOGO | PalmPay | 704****037 | Loan",
        "credit",
    )
    assert (cat, typ) == ("Loans", "income")


def test_director_fund_without_loan_word_is_unaffected():
    cat, typ = suggest_category_keyword(
        "Transfer from director | school running cost", "credit",
    )
    assert cat == "Fund from Director"


def test_loan_repayment_debit_stays_expense_not_income():
    cat, typ = suggest_category_keyword(
        "Transfer to BLESSED HOPE COOPERATIVE | loan repayment", "debit",
    )
    assert (cat, typ) == ("Loans", "expense")


def test_construction_terms_map_to_repairs_and_maintenance():
    for desc in [
        "150 blocks for construction",
        "Additional Cement for construction",
        "for plumbing construction",
        "85 percent workmanship contruction",
        "for school doors payment",
        "for pvc materials",
    ]:
        cat, typ = suggest_category_keyword(desc, "debit")
        assert cat == "Repairs and Maintenance", f"{desc!r} -> {cat}"
        assert typ == "expense"


def test_parenthesized_month_keywords_still_match_word_boundary_fix():
    # Regression: the word-boundary fix for bare "loan" (see above) broke
    # keywords that start/end with punctuation, like "(salary)" and
    # "(january" — \b can never match next to a non-word character, so
    # these never fired at all until _keyword_matches fell back to plain
    # substring containment for them specifically.
    for desc in [
        "Mrs Adeyemi Pay (Salary)",
        "Staff Pay (January) 2026",
        "Teacher wages (february) disbursement",
    ]:
        cat, typ = suggest_category_keyword(desc, "debit")
        assert cat == "Salary and Wages", f"{desc!r} -> {cat}"
        assert typ == "expense"


def test_statement_import_never_calls_an_ai(client, monkeypatch):
    import ai_worker
    for name in ("call_ai_text", "_call_ai_text"):
        monkeypatch.setattr(ai_worker, name, lambda *_: pytest.fail("import must not call an AI"))
    csv = "Date,Description,Debit,Credit\n2026-09-01,SOMETHING NOBODY HAS A RULE FOR,1000,\n"

    resp = client.post("/bank-statements", data={"bank_name": "GTB"},
                       files={"file": ("s.csv", csv.encode(), "text/csv")})

    rows = client.get(f"/bank-statements/{resp.json()['id']}/transactions").json()
    assert (rows[0]["suggested_category"], rows[0]["suggested_type"]) == ("Other", "expense")


@pytest.mark.parametrize("narration", [
    "July Payment", "July Payment + Bonus.", "September payment", "Novermber Payment",
    "MLS NOV Payment", "January 2026 payment.", "December salary payment",
])
def test_money_out_marked_with_a_month_and_payment_is_salary(narration):
    text = f"Transfer to ADA OKAFOR | OPay | 814****807 | {narration}"

    assert suggest_category_keyword(text, "debit") == ("Salary and Wages", "expense")


def test_month_and_payment_on_money_coming_in_is_not_salary():
    text = "Transfer from ADA OKAFOR | OPay | 814****807 | July Payment"

    assert suggest_category_keyword(text, "credit") == ("School Fees", "income")


@pytest.mark.parametrize("narration, category", [
    ("MLS loan July payment", "Other"),
    ("Loan payment for August", "Loans"),
    ("Payment for Painting", "Repairs and Maintenance"),
])
def test_other_payments_are_not_taken_for_salary(narration, category):
    assert suggest_category_keyword(f"Transfer to X | OPay | 1 | {narration}", "debit")[0] == category


def test_only_the_director_is_fund_from_director():
    assert suggest_category_keyword("Transfer from JOHN DOE | from director", "credit") == ("Fund from Director", "income")
    assert suggest_category_keyword("Transfer from JOHN DOE | from proprietor", "credit")[0] != "Fund from Director"
    assert suggest_category_keyword("proprietress fund", "credit")[0] != "Fund from Director"
