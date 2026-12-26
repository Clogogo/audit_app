"""Reliefs an employee claims reduce the PAYE estimate."""
from datetime import date

from models import PayrollEntry, Staff
from utils.tax_rules import pit


def test_from_2026_deductions_and_rent_relief_come_off_before_the_bands():
    # 3M less 240k pension, 75k NHF, 30k NHIS, 40k insurance, 15k interest and 200k rent relief = 2.4M
    tax = pit(3_000_000, 2026, pension=240_000, nhf=75_000, nhis=30_000, life_insurance=40_000,
              home_loan_interest=15_000, rent=1_000_000)
    assert round(tax) == 240_000


def test_rent_relief_is_capped_at_500k():
    assert pit(3_000_000, 2026, rent=10_000_000) == pit(3_000_000, 2026, rent=2_500_000)


def test_before_2026_there_is_no_rent_relief_and_pension_also_shrinks_the_allowance():
    assert pit(1_800_000, 2025, rent=1_000_000) == pit(1_800_000, 2025)
    # 1.8M less 144k pension = 1.656M; allowance 200k + 20% of that; 1,124,800 taxed
    assert round(pit(1_800_000, 2025, pension=144_000)) == 133_712


def test_deductions_saved_on_the_staff_record_reach_the_paye_return(client, db_session):
    created = client.post("/staff-directory/", json={
        "full_name": "Ada", "monthly_gross": 250_000, "pension_annual": 240_000, "rent_annual": 1_000_000,
    })
    assert created.status_code == 201, created.text
    staff_id = created.json()["id"]
    db_session.add(PayrollEntry(staff_id=staff_id, period_year=2026, period_month=10,
                                gross_salary=250_000, net_salary=250_000))
    db_session.commit()

    out = client.get("/financial-reports/paye", params={"start_date": "2026-01-01", "end_date": "2026-12-31"}).json()

    # 3M - 240k - 200k = 2.56M: 15% of 1.76M = 264k a year
    assert out["sections"][0]["rows"][0]["tax"] == 22_000.0


def test_an_edit_that_leaves_deductions_out_keeps_them(client, db_session):
    staff_id = client.post("/staff-directory/", json={"full_name": "Bola", "rent_annual": 600_000}).json()["id"]

    client.put(f"/staff-directory/{staff_id}", json={"full_name": "Bola A", "monthly_gross": 100_000})

    assert db_session.get(Staff, staff_id).rent_annual == 600_000


def test_negative_deductions_are_refused(client):
    assert client.post("/staff-directory/", json={"full_name": "C", "pension_annual": -1}).status_code == 422


def test_a_second_bonus_is_taxed_on_top_of_the_first(client, db_session):
    staff = Staff(full_name="Ada", monthly_gross=200_000)
    db_session.add(staff)
    db_session.flush()
    for month in (4, 12):
        db_session.add(PayrollEntry(staff_id=staff.id, period_year=2026, period_month=month,
                                    gross_salary=200_000, bonus=500_000, net_salary=700_000))
    db_session.commit()

    def tax(start, end):
        out = client.get("/financial-reports/paye", params={"start_date": start, "end_date": end}).json()
        return out["sections"][0]["rows"][0]["tax"]

    # 2.4M salary: 240k a year. With 1M of bonus: 402k. Two months of salary tax plus both bonuses' 162k.
    assert tax("2026-01-01", "2026-12-31") == 20_000 * 2 + 162_000
    # December on its own still knows April's bonus used up the lower band
    assert tax("2026-12-01", "2026-12-31") == 20_000 + (pit(3_400_000, 2026) - pit(2_900_000, 2026))
