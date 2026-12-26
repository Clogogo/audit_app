"""Nigerian tax rules by period. The Nigeria Tax Act 2025 applies from 1 January 2026; earlier periods stay on
PITA and CITA. These are estimates: confirm the figures with a tax adviser before filing."""
from datetime import date

NEW_RULES_FROM = date(2026, 1, 1)
FREE = float("inf")  # width of the last band

# What an employee can claim, as yearly amounts actually paid. Staff stores each as "<name>_annual".
DEDUCTIONS = ("pension", "nhf", "nhis", "life_insurance", "home_loan_interest", "rent")
RENT_RELIEF_RATE = 0.20
RENT_RELIEF_CAP = 500_000

# Annual personal income tax bands (width, rate).
BANDS_NEW = ((800_000, 0.0), (2_200_000, 0.15), (9_000_000, 0.18), (13_000_000, 0.21), (25_000_000, 0.23), (FREE, 0.25))
BANDS_OLD = ((300_000, 0.07), (300_000, 0.11), (500_000, 0.15), (500_000, 0.19), (1_600_000, 0.21), (FREE, 0.24))

# Published versions of the Act disagree on the small-company turnover limit (₦50M or ₦100M). Change it here.
SMALL_COMPANY_TURNOVER_LIMIT = 100_000_000
DISPUTED_LOWER_LIMIT = 50_000_000
SMALL_COMPANY_ASSET_LIMIT = 250_000_000
DEVELOPMENT_LEVY_RATE = 0.04
OLD_MINIMUM_TAX_RATE = 0.005


def is_new(period_end: date) -> bool:
    return period_end >= NEW_RULES_FROM


def _annual_minimum_wage(year: int) -> int:
    return 12 * (70_000 if year >= 2025 else 30_000)  # ₦70,000 from mid-2024


def pit(annual: float, year: int, **paid: float) -> float:
    """Personal income tax on a year's gross pay, after whatever the employee has paid towards DEDUCTIONS."""
    if annual <= _annual_minimum_wage(year):
        return 0.0
    amount = {name: paid.get(name) or 0.0 for name in DEDUCTIONS}
    statutory = amount["pension"] + amount["nhf"] + amount["nhis"]
    other = amount["life_insurance"] + amount["home_loan_interest"]
    if year >= NEW_RULES_FROM.year:
        rent_relief = min(amount["rent"] * RENT_RELIEF_RATE, RENT_RELIEF_CAP)
        bands, left = BANDS_NEW, max(annual - statutory - other - rent_relief, 0.0)
    else:  # consolidated relief (on pay less statutory contributions); no rent relief
        earned = max(annual - statutory, 0.0)
        allowance = max(200_000, earned * 0.01) + earned * 0.20
        bands, left = BANDS_OLD, max(earned - allowance - other, 0.0)
    tax = 0.0
    for width, rate in bands:
        taken = min(left, width)
        tax += taken * rate
        left -= taken
        if left <= 0:
            break
    return tax


def cit(turnover: float, fixed_assets: float, profit: float, period_end: date) -> dict:
    """Company income tax, and from 2026 the development levy, for a period ending on period_end."""
    warnings: list[str] = []
    levy = minimum = 0.0
    if is_new(period_end):
        small = turnover <= SMALL_COMPANY_TURNOVER_LIMIT and fixed_assets <= SMALL_COMPANY_ASSET_LIMIT
        rate = 0.0 if small else 0.30
        size = "Small company" if small else "Company"
        if not small:
            levy = round(max(profit, 0.0) * DEVELOPMENT_LEVY_RATE, 2)
        if DISPUTED_LOWER_LIMIT < turnover <= SMALL_COMPANY_TURNOVER_LIMIT:
            warnings.append("Turnover is between ₦50M and ₦100M. Published versions of the Act disagree on the "
                            "small-company limit, so confirm it with your accountant: the tax could be 30%.")
    elif turnover <= 25_000_000:
        size, rate = "Small Company (≤ ₦25M)", 0.0
    elif turnover <= 100_000_000:
        size, rate = "Medium Company (₦25M – ₦100M)", 0.20
    else:
        size, rate = "Large Company (> ₦100M)", 0.30
    tax = round(max(profit, 0.0) * rate, 2)
    if not is_new(period_end):
        minimum = round(max(turnover, 0.0) * OLD_MINIMUM_TAX_RATE, 2)
    minimum_applies = rate > 0 and minimum > tax
    effective = minimum if minimum_applies else tax
    return {
        "rules": "new" if is_new(period_end) else "old",
        "company_size": size, "tax_rate": rate, "tax_payable": tax,
        "minimum_tax": minimum, "minimum_tax_applies": minimum_applies, "effective_tax_payable": effective,
        "development_levy": levy, "total_payable": round(effective + levy, 2), "warnings": warnings,
    }
