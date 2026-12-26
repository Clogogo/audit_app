import json
import logging
from datetime import date, datetime
from typing import Optional
from collections import defaultdict

from fastapi import APIRouter, Depends, HTTPException, Query
from utils.terms import accounting_period
from utils.auth import require_permission
from utils.errors import get_or_404
from sqlalchemy.orm import Session, aliased, selectinload
from sqlalchemy import func, or_, select as sa_select

from database import get_db
from llm_providers import get_llm_client
from models import Transaction, AuditLog, BankAccount, Staff, PayrollEntry, Term, StudentPayment, BankTransaction, AppSettings
from pydantic import BaseModel as _BaseModel
from schemas import TransactionCreate, TransactionOut, TransactionPage, TransactionUpdate, TransactionSummary, TransactionAISummary, MonthlySummary
from schemas import TransactionSplitRequest
from routers.bank_statements import _transfer_is_income, _is_intra_account_transfer
from utils.account_suggestions import NON_TRADING
from utils.transaction_splits import effective_transaction_filter



class _BatchCategoryUpdate(_BaseModel):
    ids: list[int]
    category: str

router = APIRouter(prefix="/transactions", tags=["transactions"], dependencies=[Depends(require_permission("transactions"))])


logger = logging.getLogger(__name__)


def _log(db: Session, entity_id: int, action: str, old: dict = None, new: dict = None):
    db.add(AuditLog(
        entity_type="transaction",
        entity_id=entity_id,
        action=action,
        old_values=json.dumps(old) if old else None,
        new_values=json.dumps(new) if new else None,
    ))


@router.get("", response_model=TransactionPage)
def list_transactions(
    type: Optional[str] = Query(None),
    category: Optional[str] = Query(None),
    bank: Optional[str] = Query(None),
    vendor: Optional[str] = Query(None),
    start_date: Optional[date] = Query(None),
    end_date: Optional[date] = Query(None),
    limit: int = Query(100, ge=1, le=500),
    offset: int = Query(0, ge=0),
    db: Session = Depends(get_db),
):
    q = db.query(Transaction).options(selectinload(Transaction.split_lines)).filter(Transaction.split_parent_id.is_(None))
    if type:
        q = q.filter(Transaction.type == type)
    if category:
        cats = [c.strip() for c in category.split(",") if c.strip()]
        if len(cats) == 1:
            child = aliased(Transaction)
            q = q.filter(or_(
                Transaction.category.ilike(f"%{cats[0]}%"),
                db.query(child.id).filter(child.split_parent_id == Transaction.id, child.category.ilike(f"%{cats[0]}%")).exists(),
            ))
        elif cats:
            child = aliased(Transaction)
            q = q.filter(or_(
                Transaction.category.in_(cats),
                db.query(child.id).filter(child.split_parent_id == Transaction.id, child.category.in_(cats)).exists(),
            ))
    if bank:
        q = q.filter(Transaction.bank.ilike(f"%{bank}%"))
    if vendor:
        q = q.filter(Transaction.vendor.ilike(f"%{vendor}%"))
    if start_date:
        q = q.filter(Transaction.date >= start_date)
    if end_date:
        q = q.filter(Transaction.date <= end_date)
    total = q.count()
    items = q.order_by(Transaction.date.desc(), Transaction.created_at.desc()).limit(limit).offset(offset).all()
    return TransactionPage(items=items, total=total, limit=limit, offset=offset)


@router.get("/years", response_model=list[int])
def get_transaction_years(db: Session = Depends(get_db)):
    """Return distinct years that have at least one transaction, sorted descending."""
    # extract() is portable across SQLite and Postgres; strftime() is SQLite-only.
    year_col = func.extract("year", Transaction.date)
    rows = db.query(year_col).distinct().order_by(year_col.desc()).all()
    return [int(r[0]) for r in rows if r[0]]


@router.get("/summary", response_model=TransactionSummary)
def get_summary(
    start_date: Optional[date] = Query(None),
    end_date: Optional[date] = Query(None),
    bank: Optional[str] = Query(None),
    vendor: Optional[str] = Query(None),
    db: Session = Depends(get_db),
):
    # Shared WHERE conditions — transfer direction is resolved per-row below,
    # the same way Bank Account Reports' Book Balance does it, so the two pages
    # reconcile instead of silently disagreeing.
    base_conds = []
    if start_date:
        base_conds.append(Transaction.date >= start_date)
    if end_date:
        base_conds.append(Transaction.date <= end_date)
    if bank:
        base_conds.append(Transaction.bank.ilike(f"%{bank}%"))
    if vendor:
        base_conds.append(Transaction.vendor.ilike(f"%{vendor}%"))

    # Money moved between the school's own accounts, or held for someone else (NON_TRADING categories), is neither
    # income nor expense: it is left out of every total and chart below. It still moves the headline balance (see
    # internal_net), so that balance keeps reconciling with Bank Account Reports' book balance.
    effective = effective_transaction_filter()
    shown_conds = [*base_conds, effective, Transaction.category.notin_(list(NON_TRADING))]

    # Total income / expense via SQL SUM — no full ORM load
    income_total: float = db.execute(
        sa_select(func.coalesce(func.sum(Transaction.amount), 0.0))
        .where(Transaction.type == "income", *shown_conds)
    ).scalar() or 0.0

    expense_total: float = db.execute(
        sa_select(func.coalesce(func.sum(Transaction.amount), 0.0))
        .where(Transaction.type == "expense", *shown_conds)
    ).scalar() or 0.0

    internal_net: float = sum(
        (total if tx_type == "income" else -total)
        for tx_type, total in db.execute(
            sa_select(Transaction.type, func.sum(Transaction.amount))
            .where(Transaction.type.in_(["income", "expense"]), effective, Transaction.category.in_(list(NON_TRADING)), *base_conds)
            .group_by(Transaction.type)
        ).all()
    )

    # Category breakdowns via GROUP BY (transfers handled separately below)
    cat_rows = db.execute(
        sa_select(Transaction.type, Transaction.category, func.sum(Transaction.amount).label("total"))
        .where(Transaction.type != "transfer", *shown_conds)
        .group_by(Transaction.type, Transaction.category)
    ).all()

    by_category: dict[str, float] = defaultdict(float)
    expense_by_category: dict[str, float] = defaultdict(float)
    income_by_category: dict[str, float] = defaultdict(float)
    for tx_type, cat, total in cat_rows:
        by_category[cat] += total
        if tx_type == "expense":
            expense_by_category[cat] += total
        else:
            income_by_category[cat] += total

    # Monthly aggregation via GROUP BY (transfers handled separately below).
    # extract() is portable across SQLite and Postgres; strftime() is SQLite-only.
    year_col = func.extract("year", Transaction.date)
    month_col = func.extract("month", Transaction.date)
    monthly_rows = db.execute(
        sa_select(
            year_col.label("yr"),
            month_col.label("mo"),
            Transaction.type,
            func.sum(Transaction.amount).label("total"),
        )
        .where(Transaction.type != "transfer", *shown_conds)
        .group_by("yr", "mo", Transaction.type)
        .order_by("yr", "mo")
    ).all()

    monthly_map: dict[str, dict] = {}
    for yr, mo, tx_type, total in monthly_rows:
        ym = f"{int(yr):04d}-{int(mo):02d}"
        if ym not in monthly_map:
            monthly_map[ym] = {"month": date(int(yr), int(mo), 1).strftime("%b %Y"), "income": 0.0, "expenses": 0.0}
        if tx_type == "income":
            monthly_map[ym]["income"] += total
        else:
            monthly_map[ym]["expenses"] += total

    # ── Transfers: direction by actual debit/credit, mirroring Book Balance ──
    # Intra-account transfers (auto-saves, vaults) are excluded entirely. Every
    # other transfer counts as income or expense by its own recorded direction
    # (not by account type — any account can both send and receive). Transfers
    # with no linked account are skipped — direction can't be determined without one.
    transfers = (
        db.query(Transaction)
        .filter(Transaction.type == "transfer", Transaction.bank_account_id.isnot(None), *base_conds)
        .all()
    )
    for t in transfers:
        if not t.bank_account or _is_intra_account_transfer(t):
            continue
        if t.category in NON_TRADING:
            internal_net += t.amount if _transfer_is_income(t, t.bank_account.bank_name, db) else -t.amount
            continue
        ym = t.date.strftime("%Y-%m")
        if ym not in monthly_map:
            monthly_map[ym] = {"month": t.date.strftime("%b %Y"), "income": 0.0, "expenses": 0.0}

        by_category[t.category] += t.amount
        if _transfer_is_income(t, t.bank_account.bank_name, db):
            income_total += t.amount
            income_by_category[t.category] += t.amount
            monthly_map[ym]["income"] += t.amount
        else:
            expense_total += t.amount
            expense_by_category[t.category] += t.amount
            monthly_map[ym]["expenses"] += t.amount

    monthly = [MonthlySummary(**monthly_map[k]) for k in sorted(monthly_map.keys())]

    # ── Opening balances: sum across accounts in scope, mirroring Book Balance's
    # "opening + income − expense" so the headline balance reconciles too.
    accounts_q = db.query(BankAccount)
    if bank:
        accounts_q = accounts_q.filter(BankAccount.bank_name.ilike(f"%{bank}%"))
    total_opening_balance = sum(a.opening_balance or 0.0 for a in accounts_q.all())

    return TransactionSummary(
        total_income=income_total,
        total_expenses=expense_total,
        balance=total_opening_balance + income_total - expense_total + internal_net,
        by_category=dict(by_category),
        expense_by_category=dict(expense_by_category),
        income_by_category=dict(income_by_category),
        monthly=monthly,
    )


# ── AI narrative summary ────────────────────────────────────────────────────
# Cached by the *content* of the summary, not just a TTL: identical totals
# always serve the same cached narrative (no redundant AI spend), but the
# moment the underlying numbers change, the key changes and a fresh call is
# made. Capped to bound memory (simple FIFO eviction), same in-memory-cache
# style as routers/financial_statements.py.
_AI_SUMMARY_CACHE: dict[tuple, str] = {}
_AI_SUMMARY_CACHE_MAX = 64


def _ai_summary_cache_key(
    start_date: Optional[date], end_date: Optional[date], bank: Optional[str],
    vendor: Optional[str], summary: TransactionSummary,
    forecast: Optional[dict] = None,
) -> tuple:
    # The projection moves forward every day even when no new transactions
    # exist, so today's date must be part of the key whenever a forecast is
    # active — otherwise yesterday's forecast would be served forever.
    forecast_key = (
        forecast["term_id"], date.today().isoformat(),
        round(forecast["remaining_payroll"], 2),
        round(forecast["projected_income_remaining"], 2),
        round(forecast["projected_nonpayroll_expense_remaining"], 2),
        round(forecast["projected_term_end_surplus"], 2),
    ) if forecast is not None else None
    return (
        start_date, end_date, bank, vendor,
        round(summary.total_income, 2),
        round(summary.total_expenses, 2),
        round(summary.balance, 2),
        tuple((m.month, round(m.income, 2), round(m.expenses, 2)) for m in summary.monthly[-6:]),
        tuple(sorted((k, round(v, 2)) for k, v in summary.by_category.items())),
        forecast_key,
    )


def _iter_year_months(start: date, end: date):
    """Yield (year, month) tuples from start through end, inclusive."""
    if start > end:
        return
    y, m = start.year, start.month
    while (y, m) <= (end.year, end.month):
        yield y, m
        m += 1
        if m > 12:
            m = 1
            y += 1


def _build_term_forecast(term: Term, summary: TransactionSummary, db: Session) -> dict:
    """
    Forecast whether this term's profit will cover the remaining staff
    payroll before the term ends, and the projected surplus/deficit after.

    Uses a simple linear run-rate on this term's own income/expense pace so
    far — no seasonal modeling, no comparison to prior terms. Salary expenses
    already paid ("Salary and Wages" transactions) are split out of the
    historical total so they aren't double-counted against the
    forward-looking remaining_payroll figure below.
    """
    today = date.today()
    start, end = accounting_period(db, term)
    total_days = (end - start).days + 1
    elapsed_days = max(0, min((today - start).days + 1, total_days))
    remaining_days = total_days - elapsed_days

    active_staff = db.query(Staff).filter(Staff.is_active == True).all()
    active_staff_ids = [s.id for s in active_staff]
    active_monthly_cost = sum(s.monthly_gross for s in active_staff)

    remaining_months = 0
    if active_staff_ids:
        walk_start = max(today, start)
        months = list(_iter_year_months(walk_start, end))
        if months:
            # One query for every candidate month, not one query per month.
            paid_rows = (
                db.query(PayrollEntry.period_year, PayrollEntry.period_month, func.count(PayrollEntry.id))
                .filter(
                    PayrollEntry.staff_id.in_(active_staff_ids),
                    PayrollEntry.is_paid == True,
                    PayrollEntry.period_year.in_({year for year, _ in months}),
                )
                .group_by(PayrollEntry.period_year, PayrollEntry.period_month)
                .all()
            )
            paid_counts = {(year, month): count for year, month, count in paid_rows}
            # A month with only some active staff already paid still counts
            # as fully remaining — a simplification, not precise partial
            # tracking, since that would need a per-staff shortfall figure.
            for year, month in months:
                if paid_counts.get((year, month), 0) < len(active_staff_ids):
                    remaining_months += 1
    remaining_payroll = round(active_monthly_cost * remaining_months, 2)

    salary_expense_so_far = db.execute(
        sa_select(func.coalesce(func.sum(Transaction.amount), 0.0))
        .where(
            Transaction.type == "expense",
            Transaction.category == "Salary and Wages",
            Transaction.date >= start,
            Transaction.date <= end,
            effective_transaction_filter(),
        )
    ).scalar() or 0.0

    non_payroll_expenses_so_far = summary.total_expenses - salary_expense_so_far
    daily_income_rate = summary.total_income / elapsed_days if elapsed_days > 0 else 0.0
    daily_nonpayroll_expense_rate = non_payroll_expenses_so_far / elapsed_days if elapsed_days > 0 else 0.0
    projected_income_remaining = round(daily_income_rate * remaining_days, 2)
    projected_nonpayroll_expense_remaining = round(daily_nonpayroll_expense_rate * remaining_days, 2)

    current_net_position = round(summary.total_income - summary.total_expenses, 2)
    projected_term_end_surplus = round(
        current_net_position
        + projected_income_remaining
        - projected_nonpayroll_expense_remaining
        - remaining_payroll,
        2,
    )

    return {
        "term_id": term.id,
        "term_name": term.name,
        "start_date": start.isoformat(),
        "end_date": end.isoformat(),
        "total_days": total_days,
        "elapsed_days": elapsed_days,
        "remaining_days": remaining_days,
        "active_staff_count": len(active_staff_ids),
        "remaining_months": remaining_months,
        "remaining_payroll": remaining_payroll,
        "current_net_position": current_net_position,
        "projected_income_remaining": projected_income_remaining,
        "projected_nonpayroll_expense_remaining": projected_nonpayroll_expense_remaining,
        "projected_term_end_surplus": projected_term_end_surplus,
    }


def _build_ai_summary_prompt(summary: TransactionSummary, forecast: Optional[dict] = None) -> str:
    top_categories = sorted(summary.by_category.items(), key=lambda kv: -abs(kv[1]))[:5]
    categories_text = ", ".join(f"{name}: ₦{amount:,.2f}" for name, amount in top_categories)
    monthly_text = "; ".join(
        f"{m.month}: income ₦{m.income:,.2f}, expenses ₦{m.expenses:,.2f}"
        for m in summary.monthly[-6:]
    )

    forecast_instruction = ""
    forecast_text = ""
    if forecast:
        forecast_instruction = (
            " In the Forecast section, state whether the school's profit is on "
            "track to cover the remaining staff payroll before the term ends, "
            "and whether a surplus or shortfall is projected."
        )
        forecast_text = (
            f"\n\nTerm: {forecast['term_name']} ({forecast['start_date']} to {forecast['end_date']}), "
            f"{forecast['elapsed_days']} of {forecast['total_days']} days elapsed, "
            f"{forecast['remaining_days']} days remaining.\n"
            f"Remaining staff payroll obligation for the rest of the term "
            f"({forecast['remaining_months']} month(s) not yet paid, "
            f"{forecast['active_staff_count']} active staff): ₦{forecast['remaining_payroll']:,.2f}\n"
            f"Current net position this term so far (income minus expenses): "
            f"₦{forecast['current_net_position']:,.2f}\n"
            f"Projected income for the remaining {forecast['remaining_days']} days "
            f"(based on this term's pace so far): ₦{forecast['projected_income_remaining']:,.2f}\n"
            f"Projected non-payroll expenses for the remaining days: "
            f"₦{forecast['projected_nonpayroll_expense_remaining']:,.2f}\n"
            f"Projected surplus/deficit at the end of the term after paying all "
            f"remaining staff salaries: ₦{forecast['projected_term_end_surplus']:,.2f}"
        )

    return (
        "You are advising the leadership of a small school organization in "
        "Nigeria, wearing four hats at once: financial analyst, fund manager, "
        "financial controller, and development manager. All amounts are in "
        "Nigerian Naira — always use the ₦ symbol, never £, $, or any other "
        "currency.\n\n"
        "Answer exactly these questions, in this order, as four short "
        "paragraphs (2-3 sentences each), plain prose with no bullet points "
        "or numbered lists. Start each paragraph with its bold label exactly "
        "as written below, followed by a colon, then a blank line between "
        "paragraphs:\n\n"
        "**Financial Position:** What is my financial statement right now — "
        "overall position, notable spending categories, and any trend over "
        "the recent months?\n"
        "**Areas to Improve:** Given this data, what specifically should be "
        "improved — overspending categories, inefficiencies, or missed "
        "revenue opportunities?\n"
        "**Plan:** What concrete actions should leadership prioritize over "
        "the next period to act on that?\n"
        "**Forecast:** Based on the recent trend, where is this heading "
        f"next, and what should be planned for?{forecast_instruction}\n\n"
        f"Total income: ₦{summary.total_income:,.2f}\n"
        f"Total expenses: ₦{summary.total_expenses:,.2f}\n"
        f"Balance: ₦{summary.balance:,.2f}\n"
        f"Top categories: {categories_text}\n"
        f"Recent months: {monthly_text}"
        f"{forecast_text}"
    )


@router.get("/ai-summary", response_model=TransactionAISummary)
def get_ai_summary(
    start_date: Optional[date] = Query(None),
    end_date: Optional[date] = Query(None),
    bank: Optional[str] = Query(None),
    vendor: Optional[str] = Query(None),
    term_id: Optional[int] = Query(None, description="When set, also forecasts whether profit covers the remaining term payroll"),
    db: Session = Depends(get_db),
):
    """AI-generated narrative over the same data as GET /transactions/summary.
    When term_id is given, the term's accounting period (see utils/terms.py) is authoritative —
    they override start_date/end_date so the narrative and the payroll
    forecast always describe the same period, regardless of what date_range
    the caller separately passed. Never raises on AI failure — returns
    available=False instead, so the frontend can simply omit the summary
    card rather than show an error."""
    term = None
    if term_id is not None:
        term = get_or_404(db, Term, term_id, "Term")
        start_date, end_date = accounting_period(db, term)

    summary = get_summary(start_date=start_date, end_date=end_date, bank=bank, vendor=vendor, db=db)

    forecast = _build_term_forecast(term, summary, db) if term is not None else None

    cache_key = (db.info.get("school_id"), _ai_summary_cache_key(start_date, end_date, bank, vendor, summary, forecast))
    cached = _AI_SUMMARY_CACHE.get(cache_key)
    if cached is not None:
        return TransactionAISummary(narrative=cached, available=True)

    try:
        client = get_llm_client()
        prompt_messages = [{"role": "user", "content": _build_ai_summary_prompt(summary, forecast)}]
        try:
            narrative = client.create_message(
                messages=prompt_messages,
                max_tokens=1500,
                # The configured model may be a reasoning model whose internal
                # chain-of-thought is billed against max_tokens too — on
                # "medium"/default effort it can consume the whole budget
                # before ever writing the four-section answer. Providers that
                # don't support this field simply ignore it.
                extra_body={"reasoning": {"effort": "low"}},
            )
        except TypeError:
            # An older installed openai client may not accept extra_body at
            # all (raises TypeError on the unexpected kwarg rather than
            # ignoring it) — retry without it so the summary still works,
            # just without the reasoning-effort control.
            narrative = client.create_message(messages=prompt_messages, max_tokens=1500)
    except Exception as e:
        logger.warning(
            "AI summary generation failed, returning available=False: %s",
            e,
            exc_info=True,
        )
        return TransactionAISummary(narrative=None, available=False)

    if len(_AI_SUMMARY_CACHE) >= _AI_SUMMARY_CACHE_MAX:
        try:
            _AI_SUMMARY_CACHE.pop(next(iter(_AI_SUMMARY_CACHE)))
        except (StopIteration, KeyError):
            pass
    _AI_SUMMARY_CACHE[cache_key] = narrative

    return TransactionAISummary(narrative=narrative, available=True)


@router.post("", response_model=TransactionOut, status_code=201)
def create_transaction(data: TransactionCreate, db: Session = Depends(get_db)):
    tx_data = data.model_dump()
    
    # Auto-link bank account if bank name is provided but bank_account_id is not
    if not tx_data.get("bank_account_id") and tx_data.get("bank"):
        from models import BankAccount
        # Try to find bank account by matching bank name (case-insensitive)
        bank_name = tx_data["bank"].strip().lower()
        bank_account = db.query(BankAccount).filter(
            func.lower(BankAccount.bank_name) == bank_name
        ).first()
        
        if bank_account:
            tx_data["bank_account_id"] = bank_account.id
    
    tx = Transaction(**tx_data)
    db.add(tx)
    db.flush()
    _log(db, tx.id, "create", new=data.model_dump(mode="json"))

    # Auto-detect duplicates using fuzzy matching
    from routers.duplicates import detect_duplicates_for_transaction, mark_as_duplicates
    matches = detect_duplicates_for_transaction(db, tx)
    if matches:
        # Link to the best match (highest confidence)
        best_match, confidence = matches[0]
        mark_as_duplicates(db, tx, best_match, confidence)

    db.commit()
    db.refresh(tx)
    return tx


def _has_loan_or_stock_link(db: Session, tx_ids: list[int]) -> bool:
    """Records whose link to a transaction would be left behind, or silently cleared, by splitting."""
    from models import AdvancePayment, SchoolLoan, SchoolLoanPayment, StaffLoanPayment, StockMovement

    return any(
        db.query(model.id).filter(model.transaction_id.in_(tx_ids)).first()
        for model in (SchoolLoan, SchoolLoanPayment, StaffLoanPayment, AdvancePayment, StockMovement)
    )


_LINKED_MESSAGE = "A loan, advance or stock record points at this transaction. Unlink it before changing the split."


@router.put("/{tx_id}/splits", response_model=TransactionOut)
def replace_transaction_splits(tx_id: int, data: TransactionSplitRequest, db: Session = Depends(get_db)):
    """Set categorized accounting lines under one bank-facing transaction."""
    tx = db.get(Transaction, tx_id)
    if not tx:
        raise HTTPException(404, "Transaction not found")
    settings = db.query(AppSettings).first()
    if settings is not None and not settings.transaction_splits_enabled:
        raise HTTPException(409, "Transaction splitting is disabled in Settings")
    if tx.split_parent_id is not None or tx.type == "transfer":
        raise HTTPException(400, "Only an unsplit income or expense transaction can be split")
    if tx.is_potential_duplicate and not tx.duplicate_reviewed:
        raise HTTPException(409, "Resolve this possible duplicate before splitting it")
    old_lines = db.query(Transaction).filter(Transaction.split_parent_id == tx.id).all()
    old_line_ids = [line.id for line in old_lines]
    if _has_loan_or_stock_link(db, [tx.id, *old_line_ids]):
        raise HTTPException(409, _LINKED_MESSAGE)
    payroll_link_filter = PayrollEntry.transaction_id == tx.id
    if old_line_ids:
        payroll_link_filter = or_(payroll_link_filter, PayrollEntry.transaction_id.in_(old_line_ids))
    linked_payroll = db.query(PayrollEntry).filter(payroll_link_filter).all()
    salary_line_count = sum(1 for line in data.lines if line.category.strip().casefold() == "salary and wages".casefold())
    if linked_payroll and (len(linked_payroll) != 1 or salary_line_count != 1):
        raise HTTPException(
            409,
            "This transaction is linked to payroll. Keep exactly one Salary and Wages split line to move that payroll link safely, or reset payroll first.",
        )
    if old_lines and db.query(StudentPayment.id).filter(
        StudentPayment.transaction_id.in_([line.id for line in old_lines])
    ).first():
        raise HTTPException(409, "Unlink student payments from the split lines before changing the split")
    if old_lines and db.query(BankTransaction.id).filter(
        BankTransaction.matched_transaction_id.in_([line.id for line in old_lines])
    ).first():
        raise HTTPException(409, "Bank lines must match the parent transaction, not a split line")
    if db.query(StudentPayment.id).filter(StudentPayment.transaction_id == tx.id).first():
        raise HTTPException(409, "Unlink the student payment before splitting this transaction")
    if any(not line.category.strip() or not line.description.strip() for line in data.lines):
        raise HTTPException(400, "Every split line needs a category and description")
    if any(abs(line.amount * 100 - round(line.amount * 100)) > 1e-6 for line in data.lines):
        raise HTTPException(400, "Split amounts must use whole cents")
    total_cents = sum(round(line.amount * 100) for line in data.lines)
    parent_cents = round(tx.amount * 100)
    total = total_cents / 100
    if total_cents != parent_cents:
        raise HTTPException(400, f"Split lines total {total:.2f}; they must equal the transaction amount {tx.amount:.2f}")

    for old in old_lines:
        old_values = {"type": old.type, "amount": old.amount, "category": old.category, "description": old.description}
        _log(db, old.id, "delete", old=old_values)
        db.delete(old)
    db.flush()

    created = []
    for line in data.lines:
        child = Transaction(
            split_parent_id=tx.id, type=tx.type, amount=line.amount,
            currency=tx.currency, category=line.category.strip(),
            description=line.description.strip(), date=tx.date,
            vendor=(line.vendor or tx.vendor), bank=tx.bank,
            bank_account_id=tx.bank_account_id,
        )
        db.add(child)
        db.flush()
        _log(db, child.id, "create", new={"split_parent_id": tx.id, "type": child.type,
             "amount": child.amount, "category": child.category, "description": child.description})
        created.append(child)
    if linked_payroll:
        salary_child = next(child for child in created if child.category.casefold() == "salary and wages".casefold())
        linked_payroll[0].transaction_id = salary_child.id
    tx.updated_at = datetime.utcnow()
    _log(db, tx.id, "split", old={"split_count": len(old_lines)}, new={"split_count": len(created)})
    db.commit()
    db.refresh(tx)
    return tx


@router.delete("/{tx_id}/splits", response_model=TransactionOut)
def remove_transaction_splits(tx_id: int, db: Session = Depends(get_db)):
    tx = db.get(Transaction, tx_id)
    if not tx:
        raise HTTPException(404, "Transaction not found")
    settings = db.query(AppSettings).first()
    if settings is not None and not settings.transaction_splits_enabled:
        raise HTTPException(409, "Transaction splitting is disabled in Settings")
    lines = db.query(Transaction).filter(Transaction.split_parent_id == tx.id).all()
    if not lines:
        return tx
    if _has_loan_or_stock_link(db, [line.id for line in lines]):
        raise HTTPException(409, _LINKED_MESSAGE)
    if db.query(StudentPayment.id).filter(StudentPayment.transaction_id.in_([line.id for line in lines])).first():
        raise HTTPException(409, "Unlink student payments from the split lines before removing the split")
    if db.query(BankTransaction.id).filter(BankTransaction.matched_transaction_id.in_([line.id for line in lines])).first():
        raise HTTPException(409, "Bank lines must match the parent transaction, not a split line")
    if db.query(PayrollEntry.id).filter(PayrollEntry.transaction_id.in_([line.id for line in lines])).first():
        raise HTTPException(409, "Unlink or reset payroll entries linked to split lines before removing the split")
    for line in lines:
        _log(db, line.id, "delete", old={"split_parent_id": tx.id, "amount": line.amount, "category": line.category})
        db.delete(line)
    tx.updated_at = datetime.utcnow()
    _log(db, tx.id, "unsplit", old={"split_count": len(lines)}, new={"split_count": 0})
    db.commit()
    db.refresh(tx)
    return tx


@router.put("/{tx_id}", response_model=TransactionOut)
def update_transaction(tx_id: int, data: TransactionUpdate, db: Session = Depends(get_db)):
    tx = db.get(Transaction, tx_id)
    if not tx:
        raise HTTPException(404, "Transaction not found")
    if tx.split_parent_id is not None:
        raise HTTPException(409, "Edit this line through its parent transaction split")

    old = {c.name: getattr(tx, c.name) for c in Transaction.__table__.columns}
    updates = data.model_dump(exclude_none=True)
    has_splits = bool(tx.split_lines)
    if has_splits and ("amount" in updates or "type" in updates):
        raise HTTPException(409, "Change split amounts using the Split transaction action")
    # Parse date string to date object (TransactionUpdate.date is Optional[str])
    if "date" in updates:
        try:
            updates["date"] = date.fromisoformat(str(updates["date"])[:10])
        except ValueError:
            raise HTTPException(400, "Invalid date format, expected YYYY-MM-DD")
    for k, v in updates.items():
        setattr(tx, k, v)
        if has_splits and k in {"date", "currency", "bank"}:
            for child in tx.split_lines:
                setattr(child, k, v)
    tx.updated_at = datetime.utcnow()

    _log(db, tx_id, "update", old={k: str(v) for k, v in old.items()}, new={k: str(v) for k, v in updates.items()})
    db.commit()
    db.refresh(tx)
    return tx


@router.patch("/batch-category")
def batch_update_category(data: _BatchCategoryUpdate, db: Session = Depends(get_db)):
    """Set the same category on multiple transactions at once."""
    selected_rows = [db.get(Transaction, tx_id) for tx_id in data.ids]
    selected_rows = [tx for tx in selected_rows if tx]
    if any(tx.split_lines for tx in selected_rows):
        raise HTTPException(409, "Change split categories in the Split transaction editor so the allocation stays intact")
    updated = 0
    for tx in selected_rows:
        targets = tx.split_lines or [tx]
        for target in targets:
            old_cat = target.category
            target.category = data.category
            target.updated_at = datetime.utcnow()
            _log(db, target.id, "update", old={"category": old_cat}, new={"category": data.category})
        updated += 1
    db.commit()
    return {"updated": updated}


def remove_transaction(db: Session, tx: Transaction, _from_split_parent: bool = False) -> None:
    """Deletes a transaction and everything that points at it, with an audit
    entry. Does not commit."""
    if tx.split_parent_id is not None and not _from_split_parent:
        raise HTTPException(409, "Delete or change this line through its parent transaction")
    tx_id = tx.id
    if db.query(PayrollEntry.id).filter(PayrollEntry.transaction_id == tx_id).first():
        raise HTTPException(409, "Unlink or reset the payroll entry before deleting its linked transaction")
    old = {c.name: str(getattr(tx, c.name)) for c in Transaction.__table__.columns}
    _log(db, tx_id, "delete", old=old)

    # Clear reconciliation links so bank transactions don't keep a dangling reference
    from models import BankTransaction, RejectedMatch, StudentPayment
    from utils.audit import AuditLogger, student_payment_values
    for child in db.query(Transaction).filter(Transaction.split_parent_id == tx_id).all():
        remove_transaction(db, child, _from_split_parent=True)
    db.query(BankTransaction).filter(
        BankTransaction.matched_transaction_id == tx_id
    ).update(
        {"matched_transaction_id": None, "match_status": "unmatched"},
        synchronize_session=False,
    )

    # SQLite doesn't enforce the cascade, so drop the student payment here
    for payment in db.query(StudentPayment).filter(StudentPayment.transaction_id == tx_id):
        AuditLogger.log_delete(db, "student_payment", payment.id, student_payment_values(payment))
        db.delete(payment)
    db.query(RejectedMatch).filter(RejectedMatch.transaction_id == tx_id).delete()

    # Clear duplicate links on transactions that pointed at this one
    db.query(Transaction).filter(
        Transaction.duplicate_of_id == tx_id
    ).update(
        {"duplicate_of_id": None, "is_potential_duplicate": False,
         "duplicate_reviewed": False, "duplicate_confidence": None},
        synchronize_session=False,
    )

    db.delete(tx)


@router.delete("/{tx_id}")
def delete_transaction(tx_id: int, db: Session = Depends(get_db)):
    tx = db.get(Transaction, tx_id)
    if not tx:
        raise HTTPException(404, "Transaction not found")
    remove_transaction(db, tx)
    db.commit()
    return {"ok": True}
