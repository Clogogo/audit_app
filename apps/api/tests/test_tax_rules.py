"""Which tax rules apply depends on the period: the Nigeria Tax Act 2025 starts on 1 January 2026."""
from datetime import date

from models import Asset, PayrollEntry, Staff, Transaction
from utils.tax_rules import cit, pit


def _tx(db, kind, amount, category, day):
    db.add(Transaction(type=kind, amount=amount, currency="NGN", category=category, description="t", date=day))
    db.commit()


def test_paye_uses_the_old_bands_and_relief_before_2026():
    # 1.8M: relief 200k + 20% = 560k; 1.24M taxed at 7/11/15/19%
    assert round(pit(1_800_000, 2025)) == 155_600
    assert round(pit(1_800_000, 2026)) == 150_000


def test_minimum_wage_earners_pay_no_paye_in_either_period():
    assert pit(840_000, 2025) == 0 and pit(840_000, 2026) == 0
    assert pit(360_000, 2023) == 0 and pit(500_000, 2023) > 0


def test_company_tax_before_2026_keeps_the_three_tiers():
    result = cit(60_000_000, 0, 10_000_000, date(2025, 12, 31))
    assert (result["tax_rate"], result["tax_payable"], result["development_levy"]) == (0.20, 2_000_000, 0)
    assert result["minimum_tax"] == 300_000


def test_company_tax_from_2026_exempts_small_companies():
    result = cit(60_000_000, 0, 10_000_000, date(2026, 12, 31))
    assert (result["tax_rate"], result["total_payable"], result["minimum_tax"]) == (0, 0, 0)
    assert any("₦50M" in warning for warning in result["warnings"])  # the limit is disputed


def test_company_tax_from_2026_charges_others_30_percent_and_the_levy():
    for turnover, assets in ((150_000_000, 0), (60_000_000, 300_000_000)):
        result = cit(turnover, assets, 10_000_000, date(2026, 12, 31))
        assert (result["tax_payable"], result["development_levy"], result["total_payable"]) == (
            3_000_000, 400_000, 3_400_000)


def test_tax_summary_picks_the_rules_from_the_period_end(client, db_session):
    for year in (2025, 2026):
        _tx(db_session, "income", 60_000_000, "School Fees", date(year, 3, 1))

    old = client.get("/tax/summary", params={"year": 2025}).json()
    new = client.get("/tax/summary", params={"year": 2026}).json()

    assert (old["rules"], old["tax_rate"]) == ("old", 0.20)
    assert (new["rules"], new["tax_rate"], new["total_payable"]) == ("new", 0, 0)


def test_fixed_assets_in_the_register_count_towards_company_size(client, db_session):
    _tx(db_session, "income", 60_000_000, "School Fees", date(2026, 3, 1))
    db_session.add(Asset(name="Land", category="Land", purchase_date=date(2026, 1, 2),
                         purchase_cost=400_000_000, residual_value=400_000_000))
    db_session.commit()

    assert client.get("/tax/summary", params={"year": 2026}).json()["tax_rate"] == 0.30


def test_paye_return_for_2025_uses_the_2025_rules(client, db_session):
    staff = Staff(full_name="Ada", monthly_gross=150_000)
    db_session.add(staff)
    db_session.flush()
    db_session.add(PayrollEntry(staff_id=staff.id, period_year=2025, period_month=10,
                                gross_salary=150_000, net_salary=150_000))
    db_session.commit()

    out = client.get("/financial-reports/paye", params={"start_date": "2025-01-01", "end_date": "2025-12-31"}).json()

    assert out["sections"][0]["rows"][0]["tax"] == round(155_600 / 12, 2)
    assert any("2025" in note or "before 2026" in note for note in out["assumptions"])


def test_a_range_covering_both_sets_of_rules_says_so(client):
    def warnings(start, end):
        return client.get("/tax/summary", params={"start_date": start, "end_date": end}).json()["warnings"]

    assert any("2025 and 2026" in w for w in warnings("2025-07-01", "2026-06-30"))
    assert not any("2025 and 2026" in w for w in warnings("2026-01-01", "2026-12-31"))
