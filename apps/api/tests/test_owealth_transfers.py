"""Money moving between the OPay wallet and OWealth belongs to one owner: it is
never income or expense, in either direction."""
import pytest

from models import Transaction
from parsers.category_suggester import suggest_category_keyword
from routers.bank_statements import _is_intra_account_transfer
from routers.duplicates import _is_recurring_fee


@pytest.mark.parametrize("description", [
    "OWealth Withdrawal(Transaction Payment)",
    "OWealth Deposit(Transaction Refund)",
    "Auto-save to OWealth Balance",
])
@pytest.mark.parametrize("direction", ["debit", "credit"])
def test_owealth_movements_are_internal_transfers(description, direction):
    assert suggest_category_keyword(description, direction) == ("Internal Transfer", "transfer")


def test_interest_earned_in_owealth_is_still_income():
    assert suggest_category_keyword("OWealth Interest Earned", "credit") == ("Investment", "income")


@pytest.mark.parametrize("direction", ["debit", "credit"])
def test_withdrawal_and_payment_is_an_internal_transfer(direction):
    assert suggest_category_keyword("Withdrawal and Payment", direction) == ("Internal Transfer", "transfer")


def test_withdrawal_and_payment_stays_out_of_bank_report_totals():
    row = Transaction(type="transfer", description="Withdrawal and Payment", vendor=None)

    assert _is_intra_account_transfer(row)


def test_repeated_withdrawal_and_payment_rows_are_not_assumed_to_be_duplicates():
    assert _is_recurring_fee("Withdrawal and Payment")
