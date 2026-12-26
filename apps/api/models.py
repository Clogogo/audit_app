from datetime import datetime, date
from typing import Optional
from sqlalchemy import (
    Integer, String, Float, Date, DateTime, ForeignKey, Text, Enum, Index, Boolean, CheckConstraint, UniqueConstraint
)
from sqlalchemy.sql import func
from sqlalchemy.orm import Mapped, mapped_column, relationship, Session as OrmSession, with_loader_criteria
from sqlalchemy import event
from database import Base
import enum


class TransactionType(str, enum.Enum):
    expense = "expense"
    income = "income"
    transfer = "transfer"


class MatchStatus(str, enum.Enum):
    unmatched = "unmatched"
    matched = "matched"
    discrepancy = "discrepancy"


class School(Base):
    __tablename__ = "schools"
    __table_args__ = (UniqueConstraint("normalized_name", name="uq_schools_normalized_name"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    normalized_name: Mapped[str] = mapped_column(String(200), nullable=False)
    slug: Mapped[str] = mapped_column(String(120), unique=True, index=True, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    registration_pending: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


class SchoolDecision(Base):
    """The application owner's approvals and rejections. Deliberately not a school's
    data: a rejection deletes the school, and no school may read these."""
    __tablename__ = "school_decisions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    reviewed_school_id: Mapped[int] = mapped_column(Integer)  # no foreign key: the school may be deleted
    school_name: Mapped[str] = mapped_column(String(200))
    registrant_email: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    decision: Mapped[str] = mapped_column(String(20))
    decided_by: Mapped[str] = mapped_column(String(255))
    decided_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


class TenantMixin:
    school_id: Mapped[int] = mapped_column(Integer, ForeignKey("schools.id", ondelete="CASCADE"), nullable=False, default=1, index=True)


@event.listens_for(OrmSession, "do_orm_execute")
def _scope_tenant_queries(execute_state):
    """Apply the active school's boundary to ORM reads and bulk writes."""
    if not (execute_state.is_select or execute_state.is_update or execute_state.is_delete):
        return
    school_id = execute_state.session.info.get("school_id", 1)
    if school_id is None:
        return
    execute_state.statement = execute_state.statement.options(
        with_loader_criteria(TenantMixin, lambda model: model.school_id == school_id, include_aliases=True)
    )


@event.listens_for(OrmSession, "before_flush")
def _assign_tenant_to_new_rows(session, _flush_context, _instances):
    school_id = session.info.get("school_id", 1)
    if school_id is None:
        return
    for row in session.new:
        if isinstance(row, TenantMixin):
            if row.school_id is None:
                row.school_id = school_id
            elif row.school_id != school_id:
                raise ValueError("Cannot write a record for a different school")


class Role(TenantMixin, Base):
    """A named, admin-editable set of permissions. Admin/Accountant/Staff are
    seeded defaults, not hardcoded special cases — any role (other than the
    is_system-protected Admin) can be renamed, re-permissioned, or deleted."""
    __tablename__ = "roles"
    __table_args__ = (UniqueConstraint("school_id", "name", name="uq_role_school_name"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    name: Mapped[str] = mapped_column(String(100))
    description: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)
    is_system: Mapped[bool] = mapped_column(Boolean, default=False)  # Admin only — can't be deleted
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    permissions: Mapped[list["Permission"]] = relationship(
        "Permission", secondary="role_permissions", back_populates="roles"
    )
    users: Mapped[list["User"]] = relationship("User", back_populates="role")


class Permission(Base):
    """One page/section of the app (e.g. "transactions", "staff"). Fixed set,
    seeded at startup — not admin-creatable, since the sections are defined
    by the app's own nav structure, not arbitrary data."""
    __tablename__ = "permissions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    key: Mapped[str] = mapped_column(String(100), unique=True)
    label: Mapped[str] = mapped_column(String(200))

    roles: Mapped[list["Role"]] = relationship(
        "Role", secondary="role_permissions", back_populates="permissions"
    )


class RolePermission(Base):
    __tablename__ = "role_permissions"

    role_id: Mapped[int] = mapped_column(Integer, ForeignKey("roles.id", ondelete="CASCADE"), primary_key=True)
    permission_id: Mapped[int] = mapped_column(Integer, ForeignKey("permissions.id", ondelete="CASCADE"), primary_key=True)


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    email: Mapped[str] = mapped_column(String(255), unique=True, index=True)
    hashed_password: Mapped[str] = mapped_column(String(255))
    full_name: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)  # SQLite uses INTEGER for bool
    email_verified: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    is_platform_admin: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    is_admin: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)  # vestigial — superseded by role; see Role/Permission above
    role_id: Mapped[Optional[int]] = mapped_column(Integer, ForeignKey("roles.id", ondelete="SET NULL"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    role: Mapped[Optional["Role"]] = relationship("Role", back_populates="users")


class SchoolMembership(Base):
    __tablename__ = "school_memberships"
    __table_args__ = (UniqueConstraint("school_id", "user_id", name="uq_school_membership"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    school_id: Mapped[int] = mapped_column(Integer, ForeignKey("schools.id", ondelete="CASCADE"), nullable=False, index=True)
    user_id: Mapped[int] = mapped_column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    role_id: Mapped[int] = mapped_column(Integer, ForeignKey("roles.id"), nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

    school: Mapped["School"] = relationship("School")
    user: Mapped["User"] = relationship("User")
    role: Mapped["Role"] = relationship("Role")


class PasswordResetToken(Base):
    """Single-use, time-limited token emailed to a user for password
    recovery. Only token_hash (sha256 of the random token) is stored —
    never the raw token — so a DB read alone can't be used to reset an
    account."""
    __tablename__ = "password_reset_tokens"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    user_id: Mapped[int] = mapped_column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    token_hash: Mapped[str] = mapped_column(String(64), unique=True, index=True, nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime, nullable=False)
    used: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, nullable=False)


class EmailVerificationToken(Base):
    """Single-use proof that a registrant controls their email inbox."""
    __tablename__ = "email_verification_tokens"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    user_id: Mapped[int] = mapped_column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    school_id: Mapped[int] = mapped_column(Integer, ForeignKey("schools.id", ondelete="CASCADE"), nullable=False, index=True)
    token_hash: Mapped[str] = mapped_column(String(64), unique=True, index=True, nullable=False)
    new_school_registration: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime, nullable=False)
    used: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, nullable=False)


# Legacy: the receipt-upload feature was removed. The table stays so existing attachments and
# Transaction.file_id keep working (dropping it would be a destructive migration).
class UploadedFile(TenantMixin, Base):
    __tablename__ = "uploaded_files"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    original_name: Mapped[str] = mapped_column(String(255))
    stored_path: Mapped[str] = mapped_column(String(500))
    mime_type: Mapped[str] = mapped_column(String(100))
    ocr_text: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    ai_result: Mapped[Optional[str]] = mapped_column(Text, nullable=True)  # JSON string
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

    transaction: Mapped[Optional["Transaction"]] = relationship("Transaction", back_populates="file", uselist=False)


class Transaction(TenantMixin, Base):
    __tablename__ = "transactions"
    __table_args__ = (
        Index("ix_transactions_date_amount_type", "date", "amount", "type"),
        Index("ix_transactions_bank_account_id", "bank_account_id"),
        Index("ix_transactions_duplicate_flags", "duplicate_reviewed", "is_potential_duplicate"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    type: Mapped[str] = mapped_column(String(10))  # expense | income
    amount: Mapped[float] = mapped_column(Float)
    currency: Mapped[str] = mapped_column(String(10), default="USD")
    category: Mapped[str] = mapped_column(String(100))
    description: Mapped[str] = mapped_column(String(500))
    date: Mapped[date] = mapped_column(Date)
    vendor: Mapped[Optional[str]] = mapped_column(String(200), nullable=True)
    bank: Mapped[Optional[str]] = mapped_column(String(200), nullable=True)
    bank_account_id: Mapped[Optional[int]] = mapped_column(Integer, ForeignKey("bank_accounts.id", ondelete="SET NULL"), nullable=True)
    file_id: Mapped[Optional[int]] = mapped_column(Integer, ForeignKey("uploaded_files.id"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    # Duplicate detection fields
    is_potential_duplicate: Mapped[bool] = mapped_column(Boolean, default=False)  # SQLite uses 0/1 for boolean
    duplicate_of_id: Mapped[Optional[int]] = mapped_column(Integer, ForeignKey("transactions.id", ondelete="SET NULL"), nullable=True)
    duplicate_reviewed: Mapped[bool] = mapped_column(Boolean, default=False)
    duplicate_confidence: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    split_parent_id: Mapped[Optional[int]] = mapped_column(Integer, ForeignKey("transactions.id", ondelete="CASCADE"), nullable=True, index=True)

    file: Mapped[Optional[UploadedFile]] = relationship("UploadedFile", back_populates="transaction")
    bank_account: Mapped[Optional["BankAccount"]] = relationship("BankAccount", back_populates="transactions")
    audit_logs: Mapped[list["AuditLog"]] = relationship("AuditLog", back_populates="transaction", foreign_keys="AuditLog.entity_id", primaryjoin="and_(AuditLog.entity_id == Transaction.id, AuditLog.entity_type == 'transaction')", passive_deletes=True)
    bank_match: Mapped[Optional["BankTransaction"]] = relationship("BankTransaction", back_populates="matched_transaction", uselist=False)

    # Self-referential relationship for duplicates
    potential_duplicate: Mapped[Optional["Transaction"]] = relationship("Transaction", remote_side="Transaction.id", foreign_keys=[duplicate_of_id])
    split_parent: Mapped[Optional["Transaction"]] = relationship(
        "Transaction", remote_side="Transaction.id", foreign_keys=[split_parent_id], back_populates="split_lines"
    )
    split_lines: Mapped[list["Transaction"]] = relationship(
        "Transaction", foreign_keys=[split_parent_id], back_populates="split_parent", cascade="all, delete-orphan",
        order_by="Transaction.id",
    )


class BankStatement(TenantMixin, Base):
    __tablename__ = "bank_statements"
    __table_args__ = (
        Index("ix_bank_statements_bank_account_id", "bank_account_id"),
        Index("ix_bank_statements_status_created_at", "status", "created_at"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    bank_name: Mapped[str] = mapped_column(String(200))
    bank_account_id: Mapped[Optional[int]] = mapped_column(Integer, ForeignKey("bank_accounts.id", ondelete="SET NULL"), nullable=True)
    account_last4: Mapped[Optional[str]] = mapped_column(String(10), nullable=True)
    statement_period_start: Mapped[Optional[date]] = mapped_column(Date, nullable=True)
    statement_period_end: Mapped[Optional[date]] = mapped_column(Date, nullable=True)
    file_path: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)  # Only PDFs are saved to disk
    file_type: Mapped[str] = mapped_column(String(20))  # csv | excel | pdf
    status: Mapped[str] = mapped_column(String(20), default="pending")  # pending | reconciled
    # The bank's own summary block, when the file has one (used to check the import against the account record)
    opening_balance: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    closing_balance: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    total_debit: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    total_credit: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

    bank_account: Mapped[Optional["BankAccount"]] = relationship("BankAccount", back_populates="statements")
    bank_transactions: Mapped[list["BankTransaction"]] = relationship("BankTransaction", back_populates="statement", cascade="all, delete-orphan")


class BankTransaction(TenantMixin, Base):
    __tablename__ = "bank_transactions"
    __table_args__ = (
        Index("ix_bank_transactions_statement_status_date", "statement_id", "match_status", "date"),
        Index("ix_bank_transactions_statement_amount_date", "statement_id", "amount", "date"),
        Index("ix_bank_transactions_matched_transaction_id", "matched_transaction_id"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    statement_id: Mapped[int] = mapped_column(Integer, ForeignKey("bank_statements.id"))
    date: Mapped[date] = mapped_column(Date)
    description: Mapped[str] = mapped_column(String(500))
    amount: Mapped[float] = mapped_column(Float)
    transaction_type: Mapped[str] = mapped_column(String(10))  # debit | credit
    reference: Mapped[Optional[str]] = mapped_column(String(200), nullable=True)
    vendor: Mapped[Optional[str]] = mapped_column(String(200), nullable=True)  # Extracted from description
    matched_transaction_id: Mapped[Optional[int]] = mapped_column(Integer, ForeignKey("transactions.id"), nullable=True)
    match_status: Mapped[str] = mapped_column(String(20), default="unmatched")
    match_confidence: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    # AI / keyword-suggested category and type (pre-fills the import review table)
    suggested_category: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    suggested_type: Mapped[Optional[str]] = mapped_column(String(20), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

    statement: Mapped[BankStatement] = relationship("BankStatement", back_populates="bank_transactions")
    matched_transaction: Mapped[Optional[Transaction]] = relationship("Transaction", back_populates="bank_match")


class BankAccount(TenantMixin, Base):
    __tablename__ = "bank_accounts"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    bank_name: Mapped[str] = mapped_column(String(200))
    account_holder_name: Mapped[Optional[str]] = mapped_column(String(200), nullable=True)
    account_number: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)
    opening_balance: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    opening_balance_date: Mapped[Optional[date]] = mapped_column(Date, nullable=True)
    current_balance: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    __table_args__ = (
        Index("ix_bank_accounts_account_number", "account_number"),
        Index("ix_bank_accounts_bank_name_account_number", "bank_name", "account_number"),
        Index("ix_bank_accounts_lower_bank_name_account_number", func.lower(bank_name), account_number),
    )

    transactions: Mapped[list["Transaction"]] = relationship("Transaction", back_populates="bank_account")
    statements: Mapped[list["BankStatement"]] = relationship("BankStatement", back_populates="bank_account")


class Asset(TenantMixin, Base):
    __tablename__ = "assets"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    name: Mapped[str] = mapped_column(String(200))
    category: Mapped[str] = mapped_column(String(100))
    purchase_date: Mapped[date] = mapped_column(Date)
    purchase_cost: Mapped[float] = mapped_column(Float)
    useful_life_years: Mapped[float] = mapped_column(Float, default=5.0)
    depreciation_method: Mapped[str] = mapped_column(String(20), default="straight_line")
    residual_value: Mapped[float] = mapped_column(Float, default=0.0)
    notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)


class Staff(TenantMixin, Base):
    __tablename__ = "staff"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    full_name: Mapped[str] = mapped_column(String(200))
    role: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    bank_name: Mapped[Optional[str]] = mapped_column(String(200), nullable=True)
    account_number: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)
    monthly_gross: Mapped[float] = mapped_column(Float, default=0.0)
    # Yearly amounts the employee actually pays and has claimed, for the PAYE estimate (utils/tax_rules.py)
    pension_annual: Mapped[float] = mapped_column(Float, default=0.0, server_default="0")
    nhf_annual: Mapped[float] = mapped_column(Float, default=0.0, server_default="0")
    nhis_annual: Mapped[float] = mapped_column(Float, default=0.0, server_default="0")
    life_insurance_annual: Mapped[float] = mapped_column(Float, default=0.0, server_default="0")
    home_loan_interest_annual: Mapped[float] = mapped_column(Float, default=0.0, server_default="0")
    rent_annual: Mapped[float] = mapped_column(Float, default=0.0, server_default="0")
    start_date: Mapped[Optional[date]] = mapped_column(Date, nullable=True)
    end_date: Mapped[Optional[date]] = mapped_column(Date, nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    loans: Mapped[list["StaffLoan"]] = relationship("StaffLoan", back_populates="staff_member")
    payroll_entries: Mapped[list["PayrollEntry"]] = relationship("PayrollEntry", back_populates="staff_member")


class StaffLoan(TenantMixin, Base):
    __tablename__ = "staff_loans"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    staff_id: Mapped[Optional[int]] = mapped_column(Integer, ForeignKey("staff.id", ondelete="SET NULL"), nullable=True)
    employee_name: Mapped[str] = mapped_column(String(200))
    loan_amount: Mapped[float] = mapped_column(Float)
    deduction_rate: Mapped[float] = mapped_column(Float, default=0.5)
    deduction_start: Mapped[date] = mapped_column(Date)
    notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    staff_member: Mapped[Optional["Staff"]] = relationship("Staff", back_populates="loans")
    payments: Mapped[list["StaffLoanPayment"]] = relationship(
        "StaffLoanPayment", back_populates="loan", cascade="all, delete-orphan", order_by="StaffLoanPayment.paid_date"
    )


class StaffLoanPayment(TenantMixin, Base):
    __tablename__ = "staff_loan_payments"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    loan_id: Mapped[int] = mapped_column(Integer, ForeignKey("staff_loans.id", ondelete="CASCADE"))
    transaction_id: Mapped[Optional[int]] = mapped_column(Integer, ForeignKey("transactions.id", ondelete="SET NULL"), nullable=True)
    amount_paid: Mapped[float] = mapped_column(Float)
    paid_date: Mapped[date] = mapped_column(Date)
    notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    loan: Mapped["StaffLoan"] = relationship("StaffLoan", back_populates="payments")
    transaction: Mapped[Optional["Transaction"]] = relationship("Transaction")


class AdvancePayment(TenantMixin, Base):
    """A one-off salary advance/IOU given to a staff member — recovered in
    full from the next payroll run processed after it's recorded, not
    repaid in installments like StaffLoan. One row per advance; no separate
    payments sub-table since recovery is a single event."""
    __tablename__ = "advance_payments"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    staff_id: Mapped[int] = mapped_column(Integer, ForeignKey("staff.id", ondelete="CASCADE"), nullable=False)
    amount: Mapped[float] = mapped_column(Float, nullable=False)
    remaining_amount: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    date_issued: Mapped[date] = mapped_column(Date, nullable=False)
    transaction_id: Mapped[Optional[int]] = mapped_column(Integer, ForeignKey("transactions.id", ondelete="SET NULL"), nullable=True)
    is_recovered: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    recovered_period_year: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    recovered_period_month: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    staff_member: Mapped["Staff"] = relationship("Staff")
    transaction: Mapped[Optional["Transaction"]] = relationship("Transaction")


class SchoolLoan(TenantMixin, Base):
    """A loan the school has borrowed (collected) from a lender, e.g. a bank or cooperative."""
    __tablename__ = "school_loans"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    lender_name: Mapped[str] = mapped_column(String(200))
    loan_amount: Mapped[float] = mapped_column(Float)
    interest_rate: Mapped[float] = mapped_column(Float, default=0.0)  # annual %, reference/display only
    total_interest_due: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)  # agreed total interest, not auto-computed from interest_rate
    collected_date: Mapped[date] = mapped_column(Date)
    transaction_id: Mapped[Optional[int]] = mapped_column(Integer, ForeignKey("transactions.id", ondelete="SET NULL"), nullable=True, unique=True)  # the income transaction recording the cash actually received from the lender — unique so two loans can never double-count the same transaction (app-layer check in the router is the friendly-error path; this is the backstop)
    notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    payments: Mapped[list["SchoolLoanPayment"]] = relationship(
        "SchoolLoanPayment", back_populates="loan", cascade="all, delete-orphan", order_by="SchoolLoanPayment.paid_date"
    )
    transaction: Mapped[Optional["Transaction"]] = relationship("Transaction")


class SchoolLoanPayment(TenantMixin, Base):
    """A repayment installment on a SchoolLoan, split into principal / interest / misc charges."""
    __tablename__ = "school_loan_payments"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    loan_id: Mapped[int] = mapped_column(Integer, ForeignKey("school_loans.id", ondelete="CASCADE"))
    transaction_id: Mapped[Optional[int]] = mapped_column(Integer, ForeignKey("transactions.id", ondelete="SET NULL"), nullable=True)
    amount_paid: Mapped[float] = mapped_column(Float)       # total cash paid this installment
    interest_amount: Mapped[float] = mapped_column(Float, default=0.0)  # portion that is interest
    misc_amount: Mapped[float] = mapped_column(Float, default=0.0)      # portion that is misc fees/charges
    paid_date: Mapped[date] = mapped_column(Date)
    notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    loan: Mapped["SchoolLoan"] = relationship("SchoolLoan", back_populates="payments")
    transaction: Mapped[Optional["Transaction"]] = relationship("Transaction")


class PayrollEntry(TenantMixin, Base):
    __tablename__ = "payroll_entries"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    staff_id: Mapped[int] = mapped_column(Integer, ForeignKey("staff.id", ondelete="CASCADE"))
    period_year: Mapped[int] = mapped_column(Integer)
    period_month: Mapped[int] = mapped_column(Integer)
    gross_salary: Mapped[float] = mapped_column(Float)
    bonus: Mapped[float] = mapped_column(Float, default=0.0)
    loan_deduction: Mapped[float] = mapped_column(Float, default=0.0)
    advance_deduction: Mapped[float] = mapped_column(Float, default=0.0)
    other_deductions: Mapped[float] = mapped_column(Float, default=0.0)
    net_salary: Mapped[float] = mapped_column(Float)
    is_paid: Mapped[bool] = mapped_column(Boolean, default=False)
    paid_date: Mapped[Optional[date]] = mapped_column(Date, nullable=True)
    transaction_id: Mapped[Optional[int]] = mapped_column(Integer, ForeignKey("transactions.id", ondelete="SET NULL"), nullable=True)
    notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    staff_member: Mapped["Staff"] = relationship("Staff", back_populates="payroll_entries")


class TeacherBonus(TenantMixin, Base):
    """A bonus award for a staff member, feeding automatically into payroll.
    The qualifying judgment (class average, punctuality rating, "the
    referred teacher stayed", etc.) happens outside this app — recording
    it here already is the approval, same as StaffLoan/AdvancePayment.

    One-time (frequency="onetime"): feeds into exactly period_year/
    period_month; amount is computed and stored at create/update time so a
    later salary change never retroactively changes a historical bonus.

    Monthly (frequency="monthly"): period_year/period_month is the START
    month; it feeds into every payroll month from there onward (through
    end_year/end_month inclusive, or indefinitely if those are None). Its
    amount is NOT frozen — payroll recomputes it from the staff member's
    CURRENT salary each month (percentage/basis_amount unchanged, so a
    raise flows through automatically), matching how loan/advance
    deductions already work. The stored `amount` column is only an
    at-creation preview for display before the first real computation."""
    __tablename__ = "teacher_bonuses"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    staff_id: Mapped[int] = mapped_column(Integer, ForeignKey("staff.id", ondelete="CASCADE"))
    bonus_type: Mapped[str] = mapped_column(String(50))    # performance | punctuality | student_referral | teacher_referral | loyalty | annual_high_performance | ...
    percentage: Mapped[float] = mapped_column(Float)        # e.g. 10.0, 5.0, 20.0 — editable per record, not locked to type
    basis_amount: Mapped[float] = mapped_column(Float)      # what the percentage applies to — usually the staff member's own salary, but the referred student's fee for student_referral
    amount: Mapped[float] = mapped_column(Float)            # computed: round(percentage / 100 * basis_amount, 2)
    frequency: Mapped[str] = mapped_column(String(20), default="onetime")  # "onetime" | "monthly"
    period_year: Mapped[int] = mapped_column(Integer)       # which payroll month this bonus feeds into (or the start month, if monthly)
    period_month: Mapped[int] = mapped_column(Integer)
    end_year: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)   # monthly only; None = recurs indefinitely
    end_month: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    term_id: Mapped[Optional[int]] = mapped_column(Integer, ForeignKey("terms.id", ondelete="SET NULL"), nullable=True)
    notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    staff: Mapped["Staff"] = relationship("Staff")
    term: Mapped[Optional["Term"]] = relationship("Term")


class BonusType(TenantMixin, Base):
    """Admin-managed bonus type definitions — replaces a fixed, code-only
    list so new bonus schemes can be added from the UI. TeacherBonus.bonus_type
    references this table's key by convention only (free text, like
    Transaction.category), not a real FK — so retiring a type (is_active=False,
    never a hard delete) can't ever break a historical TeacherBonus row."""
    __tablename__ = "bonus_types"
    __table_args__ = (UniqueConstraint("school_id", "key", name="uq_bonus_type_school_key"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    key: Mapped[str] = mapped_column(String(100))  # slugified from label at creation, immutable after
    label: Mapped[str] = mapped_column(String(200))
    description: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)
    calculation_method: Mapped[str] = mapped_column(String(20), default="percentage")  # "percentage" | "flat_amount"
    basis_is_salary: Mapped[bool] = mapped_column(Boolean, default=True)  # only meaningful for "percentage": True auto-fills basis_amount from staff.monthly_gross, False leaves it a manual entry
    default_percentage: Mapped[float] = mapped_column(Float, default=0.0)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)


class Term(TenantMixin, Base):
    __tablename__ = "terms"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    name: Mapped[str] = mapped_column(String(100))
    term_number: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)  # 1/2/3 within the school year — used to build student payment-reference codes (MLS/{class_code}/{term_number}{serial:02d})
    academic_year: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)  # e.g. 2026 for the 2026/2027 school year — shared by all terms of that year, so student serial numbers pool across them instead of resetting each term
    start_date: Mapped[date] = mapped_column(Date)
    end_date: Mapped[date] = mapped_column(Date)
    closing_date: Mapped[Optional[date]] = mapped_column(Date, nullable=True)  # books close; blank means end_date
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


class Class(TenantMixin, Base):
    """A class/grade level, CRUD-managed by admins — not hardcoded, so a
    new class can be added without a code change. `code` is what
    Enrollment.class_code and the payment-reference format embed."""
    __tablename__ = "classes"
    __table_args__ = (UniqueConstraint("school_id", "code", name="uq_class_school_code"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    code: Mapped[str] = mapped_column(String(5))
    name: Mapped[str] = mapped_column(String(100))
    teacher_id: Mapped[Optional[int]] = mapped_column(Integer, ForeignKey("staff.id", ondelete="SET NULL"), nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

    teacher: Mapped[Optional["Staff"]] = relationship("Staff")

    @property
    def teacher_name(self) -> Optional[str]:
        return self.teacher.full_name if self.teacher else None


class PaymentType(TenantMixin, Base):
    """A kind of fee a student can pay (school fee, lesson fee, party money,
    book money, ...) — CRUD-managed, not hardcoded, so a new fee type can be
    added without a code change. `key` is the stable identifier stored on
    StudentPayment.payment_type; it never changes after creation."""
    __tablename__ = "payment_types"
    __table_args__ = (UniqueConstraint("school_id", "key", name="uq_payment_type_school_key"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    key: Mapped[str] = mapped_column(String(30))
    label: Mapped[str] = mapped_column(String(100))
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


class Charge(TenantMixin, Base):
    """A fee students owe — the UI calls this a "payment". It targets exactly
    one of a class (everyone enrolled in it that term, including late
    joiners) or a single student. Money actually received is a
    StudentPayment, which may point back here."""
    __tablename__ = "charges"
    __table_args__ = (
        CheckConstraint("(class_code IS NULL) <> (student_id IS NULL)", name="ck_charge_one_target"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    name: Mapped[str] = mapped_column(String(100))
    amount: Mapped[float] = mapped_column(Float)
    payment_type: Mapped[str] = mapped_column(String(30))  # PaymentType.key
    term_id: Mapped[int] = mapped_column(Integer, ForeignKey("terms.id", ondelete="CASCADE"), index=True)
    class_code: Mapped[Optional[str]] = mapped_column(String(5), nullable=True)
    student_id: Mapped[Optional[int]] = mapped_column(Integer, ForeignKey("students.id", ondelete="CASCADE"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


class Student(TenantMixin, Base):
    """A pupil's permanent identity — independent of class or term, which
    change via Enrollment as the student is promoted each year."""
    __tablename__ = "students"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    name: Mapped[str] = mapped_column(String(200))
    guardian_name: Mapped[Optional[str]] = mapped_column(String(200), nullable=True)
    guardian_phone: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

    enrollments: Mapped[list["Enrollment"]] = relationship(
        "Enrollment", back_populates="student", cascade="all, delete-orphan", order_by="Enrollment.id"
    )


class Enrollment(TenantMixin, Base):
    """A student's placement in one class for one term. This, not Student, is
    what the payment-reference code encodes — the code changes every term as
    students are promoted, so serial_number is scoped per (term_id, class_code),
    not per student."""
    __tablename__ = "enrollments"
    __table_args__ = (
        UniqueConstraint("term_id", "class_code", "serial_number", name="uq_enrollment_term_class_serial"),
        UniqueConstraint("student_id", "term_id", name="uq_enrollment_student_term"),  # one class per student per term
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    student_id: Mapped[int] = mapped_column(Integer, ForeignKey("students.id", ondelete="CASCADE"))
    term_id: Mapped[int] = mapped_column(Integer, ForeignKey("terms.id", ondelete="CASCADE"))
    class_code: Mapped[str] = mapped_column(String(5))
    serial_number: Mapped[int] = mapped_column(Integer)
    # discount for this term: None, or "percent"/"fixed" off the charges listed (JSON ids)
    discount_type: Mapped[Optional[str]] = mapped_column(String(10), nullable=True)
    discount_value: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    discount_charge_ids: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

    student: Mapped["Student"] = relationship("Student", back_populates="enrollments")
    term: Mapped["Term"] = relationship("Term")
    payments: Mapped[list["StudentPayment"]] = relationship(
        "StudentPayment", back_populates="enrollment", cascade="all, delete-orphan"
    )


class StudentPayment(TenantMixin, Base):
    """Links an existing income Transaction to the Enrollment (and therefore
    Student) it was identified as paying for. Attribution only — no
    invoice/amount-due tracking, per Lucky's call to keep this a matcher,
    not a billing system."""
    __tablename__ = "student_payments"
    __table_args__ = (UniqueConstraint("school_id", "receipt_number", name="uq_student_payments_receipt_number"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    enrollment_id: Mapped[int] = mapped_column(Integer, ForeignKey("enrollments.id", ondelete="CASCADE"))
    transaction_id: Mapped[int] = mapped_column(Integer, ForeignKey("transactions.id", ondelete="CASCADE"), unique=True)  # a transaction can only ever belong to one student
    match_method: Mapped[str] = mapped_column(String(20))  # manual (recorded) | linked | exact_code | name_match
    payment_type: Mapped[str] = mapped_column(String(30))  # PaymentType.key
    charge_id: Mapped[Optional[int]] = mapped_column(Integer, ForeignKey("charges.id"), nullable=True)  # which charge this money was recorded against
    # set when the money is the whole family's; enrollment_id is then just one member's
    family_id: Mapped[Optional[int]] = mapped_column(Integer, ForeignKey("families.id"), nullable=True)
    # the school receipt issued for this money; the photo is kept here because the server's disk is wiped on redeploy
    receipt_number: Mapped[Optional[str]] = mapped_column(String(30), nullable=True)
    receipt_data: Mapped[Optional[str]] = mapped_column(Text, nullable=True, deferred=True)  # base64
    receipt_mime: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

    enrollment: Mapped["Enrollment"] = relationship("Enrollment", back_populates="payments")
    transaction: Mapped["Transaction"] = relationship("Transaction")


class Family(TenantMixin, Base):
    """Students whose parent pays for them together. `prefix` and the id make
    up the family's payment code, so renaming never changes it."""
    __tablename__ = "families"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    name: Mapped[str] = mapped_column(String(100))
    prefix: Mapped[str] = mapped_column(String(4))
    guardian_name: Mapped[Optional[str]] = mapped_column(String(200), nullable=True)
    guardian_phone: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

    members: Mapped[list["FamilyMember"]] = relationship(
        "FamilyMember", cascade="all, delete-orphan", order_by="FamilyMember.position"
    )


class FamilyMember(TenantMixin, Base):
    """A student's place in a family; `position` is the order they are paid in."""
    __tablename__ = "family_members"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    family_id: Mapped[int] = mapped_column(Integer, ForeignKey("families.id", ondelete="CASCADE"), index=True)
    student_id: Mapped[int] = mapped_column(Integer, ForeignKey("students.id", ondelete="CASCADE"), unique=True)
    position: Mapped[int] = mapped_column(Integer)

    student: Mapped["Student"] = relationship("Student")


class RejectedMatch(TenantMixin, Base):
    """A match a person undid, so Auto-Match doesn't make it again."""
    __tablename__ = "rejected_matches"

    transaction_id: Mapped[int] = mapped_column(Integer, ForeignKey("transactions.id", ondelete="CASCADE"), primary_key=True)
    enrollment_id: Mapped[int] = mapped_column(Integer, ForeignKey("enrollments.id", ondelete="CASCADE"), primary_key=True)


class InventoryItem(TenantMixin, Base):
    """A catalog entry for something the school buys and sells — books,
    uniforms, textbooks. quantity_on_hand is a denormalized running balance
    mutated directly by StockRequest fulfillment and manual adjustments
    (same pattern as AdvancePayment.remaining_amount), not derived by
    summing StockMovement rows on every read."""
    __tablename__ = "inventory_items"
    __table_args__ = (UniqueConstraint("school_id", "sku", name="uq_inventory_item_school_sku"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    name: Mapped[str] = mapped_column(String(200))
    sku: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)
    category: Mapped[str] = mapped_column(String(100))
    unit: Mapped[str] = mapped_column(String(20), default="piece")
    unit_cost: Mapped[float] = mapped_column(Float, default=0.0)
    unit_price: Mapped[float] = mapped_column(Float, default=0.0)
    quantity_on_hand: Mapped[int] = mapped_column(Integer, default=0)
    reorder_level: Mapped[int] = mapped_column(Integer, default=0)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    movements: Mapped[list["StockMovement"]] = relationship("StockMovement", back_populates="item")
    requests: Mapped[list["StockRequest"]] = relationship(
        "StockRequest", back_populates="item", cascade="all, delete-orphan"
    )


class StockRequest(TenantMixin, Base):
    """A purchase (restock) or sale (issue/sell) intent. Fulfilling one
    creates exactly one StockMovement and updates the item's
    quantity_on_hand; it never auto-creates a financial Transaction —
    that's linked manually later, same as StaffLoanPayment/AdvancePayment."""
    __tablename__ = "stock_requests"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    item_id: Mapped[int] = mapped_column(Integer, ForeignKey("inventory_items.id", ondelete="CASCADE"))
    request_type: Mapped[str] = mapped_column(String(10))     # purchase | sale
    quantity: Mapped[int] = mapped_column(Integer)
    unit_amount: Mapped[float] = mapped_column(Float)         # cost/unit if purchase, price/unit if sale
    counterparty: Mapped[Optional[str]] = mapped_column(String(200), nullable=True)  # supplier or buyer name
    status: Mapped[str] = mapped_column(String(20), default="pending")  # pending | fulfilled | cancelled
    request_date: Mapped[date] = mapped_column(Date)
    fulfilled_date: Mapped[Optional[date]] = mapped_column(Date, nullable=True)
    notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    item: Mapped["InventoryItem"] = relationship("InventoryItem", back_populates="requests")
    movement: Mapped[Optional["StockMovement"]] = relationship(
        "StockMovement", back_populates="request", uselist=False
    )


class StockMovement(TenantMixin, Base):
    """Append-only ledger of every quantity change — every fulfilled
    StockRequest and every manual adjustment writes exactly one row here,
    and rows are never edited or deleted."""
    __tablename__ = "stock_movements"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    item_id: Mapped[Optional[int]] = mapped_column(
        Integer, ForeignKey("inventory_items.id", ondelete="SET NULL"), nullable=True
    )
    movement_type: Mapped[str] = mapped_column(String(20))    # purchase_in | sale_out | adjustment_in | adjustment_out
    quantity: Mapped[int] = mapped_column(Integer)             # always positive; direction implied by movement_type
    unit_amount: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    # Cost basis snapshot, set only on sale_out — the item's unit_cost at
    # the moment of sale, so profit (unit_amount - unit_cost) x quantity
    # stays correct forever even if the item's cost is edited later. Same
    # snapshot-at-event-time principle as PayrollEntry.gross_salary copying
    # Staff.monthly_gross when a payroll run is processed.
    unit_cost: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    date: Mapped[date] = mapped_column(Date)
    request_id: Mapped[Optional[int]] = mapped_column(
        Integer, ForeignKey("stock_requests.id", ondelete="SET NULL"), nullable=True
    )
    transaction_id: Mapped[Optional[int]] = mapped_column(
        Integer, ForeignKey("transactions.id", ondelete="SET NULL"), nullable=True
    )
    notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

    item: Mapped[Optional["InventoryItem"]] = relationship("InventoryItem", back_populates="movements")
    request: Mapped[Optional["StockRequest"]] = relationship("StockRequest", back_populates="movement")
    transaction: Mapped[Optional["Transaction"]] = relationship("Transaction")


class SchoolProfile(TenantMixin, Base):
    """Per-school singleton holding the school's identity — name, tagline,
    contact details, and logo. The logo is stored in the database as base64
    (not on disk) because the production filesystem is ephemeral; the 500KB
    upload cap keeps the row small. Consumed by the app header and PDF
    report covers."""
    __tablename__ = "school_profile"
    __table_args__ = (UniqueConstraint("school_id", name="uq_school_profile_school_id"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(200))
    tagline: Mapped[Optional[str]] = mapped_column(String(200), nullable=True)
    phone: Mapped[Optional[str]] = mapped_column(String(200), nullable=True)
    website: Mapped[Optional[str]] = mapped_column(String(300), nullable=True)
    address: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)
    country: Mapped[str] = mapped_column(String(100), default="Nigeria")
    logo_data: Mapped[Optional[str]] = mapped_column(Text, nullable=True)  # base64, no data: prefix
    logo_mime: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)


class AppSettings(TenantMixin, Base):
    """Per-school application settings. Add future feature switches here."""
    __tablename__ = "app_settings"
    __table_args__ = (UniqueConstraint("school_id", name="uq_app_settings_school_id"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    transaction_splits_enabled: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)


class AuditLog(TenantMixin, Base):
    __tablename__ = "audit_logs"
    __table_args__ = (
        Index("ix_audit_logs_entity_type_entity_id_timestamp", "entity_type", "entity_id", "timestamp"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    entity_type: Mapped[str] = mapped_column(String(50))
    entity_id: Mapped[int] = mapped_column(Integer)
    action: Mapped[str] = mapped_column(String(50))
    old_values: Mapped[Optional[str]] = mapped_column(Text, nullable=True)   # JSON
    new_values: Mapped[Optional[str]] = mapped_column(Text, nullable=True)   # JSON
    timestamp: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

    transaction: Mapped[Optional[Transaction]] = relationship(
        "Transaction",
        back_populates="audit_logs",
        foreign_keys=[entity_id],
        primaryjoin="and_(AuditLog.entity_id == Transaction.id, AuditLog.entity_type == 'transaction')",
        viewonly=True,
    )


class IdempotencyKey(TenantMixin, Base):
    """One row per client-supplied Idempotency-Key that's been successfully
    used on a money-creating write. A second request with the same key hits
    the unique constraint and is rejected as a duplicate submission (double
    click, or a client retrying a request whose response it never saw)."""
    __tablename__ = "idempotency_keys"
    __table_args__ = (UniqueConstraint("school_id", "key", name="uq_idempotency_school_key"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    key: Mapped[str] = mapped_column(String(100), index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


class ChartAccount(TenantMixin, Base):
    """One account of the Chart of Accounts (imported from CSV). Only accounts with no
    children (`is_postable`) can receive transactions."""
    __tablename__ = "chart_accounts"
    __table_args__ = (UniqueConstraint("school_id", "code", name="uq_chart_account_school_code"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    code: Mapped[str] = mapped_column(String(30), index=True)
    name: Mapped[str] = mapped_column(String(300))
    description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    level: Mapped[Optional[str]] = mapped_column(String(10), nullable=True)
    parent_code: Mapped[Optional[str]] = mapped_column(String(30), nullable=True)
    category: Mapped[str] = mapped_column(String(20))              # Assets | Liabilities | Equity | Income | Expenses
    statement_type: Mapped[Optional[str]] = mapped_column(String(80), nullable=True)
    statement_section: Mapped[str] = mapped_column(String(120))
    normal_balance: Mapped[str] = mapped_column(String(10))        # Debit | Credit
    cash_flow_category: Mapped[Optional[str]] = mapped_column(String(80), nullable=True)
    fsli: Mapped[Optional[str]] = mapped_column(String(150), nullable=True)
    scope: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    status: Mapped[str] = mapped_column(String(20), default="Active")
    is_postable: Mapped[bool] = mapped_column(Boolean, default=True)


class AccountMapping(TenantMixin, Base):
    """Which chart account a transaction category posts to, per direction (income / expense)."""
    __tablename__ = "account_mappings"
    __table_args__ = (UniqueConstraint("school_id", "category", "tx_type", name="uq_account_mapping_school_category_type"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    category: Mapped[str] = mapped_column(String(100))
    tx_type: Mapped[str] = mapped_column(String(10))               # income | expense
    account_code: Mapped[str] = mapped_column(String(30))
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)


class PayrollReconciliation(TenantMixin, Base):
    """The payroll schedule last reconciled for a month, kept for reference. Only the schedule is stored
    (rows as JSON); the comparison with the bank and the staff directory is recomputed whenever it is opened."""
    __tablename__ = "payroll_reconciliations"
    __table_args__ = (UniqueConstraint("school_id", "period_year", "period_month", name="uq_payroll_reconciliation_school_period"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    period_year: Mapped[int] = mapped_column(Integer)
    period_month: Mapped[int] = mapped_column(Integer)
    schedule_json: Mapped[str] = mapped_column(Text)   # {"rows": [...], "skipped": [...], "notes": [...]}
    saved_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)


class SystemLog(Base):
    """Server warnings and errors (see utils/system_log.py)."""
    __tablename__ = "system_logs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    level: Mapped[str] = mapped_column(String(10))
    source: Mapped[str] = mapped_column(String(100))
    message: Mapped[str] = mapped_column(Text)
    detail: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    timestamp: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


class LibraryBook(TenantMixin, Base):
    """A school textbook title and how many copies the school owns."""
    __tablename__ = "library_books"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    title: Mapped[str] = mapped_column(String(200))
    subject: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    class_level: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)
    copies: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


class BookLoan(TenantMixin, Base):
    """Copies held by a teacher until returned_on is set."""
    __tablename__ = "book_loans"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    book_id: Mapped[int] = mapped_column(Integer, ForeignKey("library_books.id"), index=True)
    # The name is copied so the record survives the teacher leaving the directory.
    staff_id: Mapped[Optional[int]] = mapped_column(Integer, ForeignKey("staff.id", ondelete="SET NULL"), nullable=True)
    teacher_name: Mapped[str] = mapped_column(String(200))
    quantity: Mapped[int] = mapped_column(Integer)
    issued_on: Mapped[date] = mapped_column(Date)
    returned_on: Mapped[Optional[date]] = mapped_column(Date, nullable=True)

    book: Mapped["LibraryBook"] = relationship("LibraryBook")

    @property
    def book_title(self) -> str:
        return self.book.title
