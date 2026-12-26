"""Helpers for keeping bank-facing parent transactions out of accounting totals."""
from sqlalchemy import exists, select
from sqlalchemy.orm import aliased

from models import Transaction


def effective_transaction_filter():
    """Keep standalone transactions and split children; skip parents with children."""
    child = aliased(Transaction)
    return ~exists(select(child.id).where(child.split_parent_id == Transaction.id))
