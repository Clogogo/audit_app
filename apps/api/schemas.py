from datetime import date, datetime
from typing import Optional, Any
from pydantic import BaseModel, EmailStr, Field, field_validator


# ── Authentication ────────────────────────────────────────────────────────────

class UserRegister(BaseModel):
    """Schema for user registration."""
    email: EmailStr
    password: str
    full_name: Optional[str] = Field(default=None, max_length=100)
    school_name: str = Field(min_length=2, max_length=200)


class UserLogin(BaseModel):
    """Schema for user login."""
    email: EmailStr
    password: str


class ForgotPasswordRequest(BaseModel):
    """Schema for requesting a password-reset email."""
    email: EmailStr


class VerifyEmailRequest(BaseModel):
    token: str
    password: str


class ResendVerificationRequest(BaseModel):
    email: EmailStr


class ResetPasswordRequest(BaseModel):
    """Schema for completing a password reset using the token emailed by
    POST /auth/forgot-password."""
    token: str
    new_password: str


class ChangePasswordRequest(BaseModel):
    """Schema for an authenticated user changing their own password."""
    current_password: str
    new_password: str


class Token(BaseModel):
    """Schema for JWT token response."""
    access_token: str
    token_type: str = "bearer"
    school_id: Optional[int] = None


class RoleOut(BaseModel):
    """Schema for role information — includes just the permission keys the
    frontend needs to check against, not the full Permission objects."""
    id: int
    name: str
    description: Optional[str]
    is_system: bool
    permissions: list[str]

    model_config = {"from_attributes": True}

    @field_validator("permissions", mode="before")
    @classmethod
    def _permission_keys(cls, value):
        # `Role.permissions` (the ORM relationship) is a list of Permission
        # objects, not strings — extract .key so response_model=UserOut/RoleOut
        # can validate straight off the ORM object with no manual serializer.
        return [p.key if hasattr(p, "key") else p for p in value]


class RoleIn(BaseModel):
    """Create/update body for POST/PUT /roles — admin-only."""
    name: str
    description: Optional[str] = None
    permission_keys: list[str] = []


class PermissionOut(BaseModel):
    """One of the fixed, app-defined permission keys — not admin-creatable,
    only assignable to roles."""
    key: str
    label: str

    model_config = {"from_attributes": True}


class UserOut(BaseModel):
    """Schema for user information response."""
    id: int
    email: str
    full_name: Optional[str]
    is_active: bool
    is_platform_admin: bool = False
    role: Optional[RoleOut]
    created_at: datetime

    model_config = {"from_attributes": True}


class UserAdminUpdate(BaseModel):
    """Partial-update body for PATCH /users/{user_id} — admin-only."""
    is_active: Optional[bool] = None
    role_id: Optional[int] = None
    full_name: Optional[str] = None

    @field_validator("full_name")
    @classmethod
    def full_name_not_blank(cls, v: Optional[str]) -> Optional[str]:
        if v is not None and not v.strip():
            raise ValueError("full_name cannot be blank")
        return v.strip() if v is not None else v


# ── Transactions ──────────────────────────────────────────────────────────────

class TransactionCreate(BaseModel):
    type: str
    amount: float
    currency: str = "NGN"
    category: str
    description: str
    date: date
    vendor: Optional[str] = None
    bank: Optional[str] = None
    bank_account_id: Optional[int] = None
    file_id: Optional[int] = None


class TransactionUpdate(BaseModel):
    type: Optional[str] = None
    amount: Optional[float] = None
    currency: Optional[str] = None
    category: Optional[str] = None
    description: Optional[str] = None
    date: Optional[str] = None  # accept ISO string; parsed to date in the handler
    vendor: Optional[str] = None
    bank: Optional[str] = None


class TransactionSplitOut(BaseModel):
    id: int
    type: str
    amount: float
    currency: str
    category: str
    description: str
    date: date
    vendor: Optional[str] = None
    split_parent_id: Optional[int] = None

    model_config = {"from_attributes": True}


class TransactionOut(BaseModel):
    id: int
    type: str
    amount: float
    currency: str
    category: str
    description: str
    date: date
    vendor: Optional[str]
    bank: Optional[str]
    bank_account_id: Optional[int]
    file_id: Optional[int]
    created_at: datetime
    updated_at: datetime
    # Duplicate detection fields
    is_potential_duplicate: bool = False
    duplicate_of_id: Optional[int] = None
    duplicate_reviewed: bool = False
    duplicate_confidence: Optional[float] = None
    student_name: Optional[str] = None  # filled in by the Duplicates queue only
    split_parent_id: Optional[int] = None
    split_lines: list["TransactionSplitOut"] = []

    model_config = {"from_attributes": True}


class TransactionSplitIn(BaseModel):
    amount: float = Field(gt=0, allow_inf_nan=False)
    category: str = Field(min_length=1, max_length=100)
    description: str = Field(min_length=1, max_length=500)
    vendor: Optional[str] = None


class TransactionSplitRequest(BaseModel):
    lines: list[TransactionSplitIn] = Field(min_length=2)


class TransactionPage(BaseModel):
    items: list["TransactionOut"]
    total: int
    limit: int
    offset: int


class MonthlySummary(BaseModel):
    month: str
    income: float
    expenses: float


class TransactionSummary(BaseModel):
    total_income: float
    total_expenses: float
    balance: float
    by_category: dict[str, float]          # kept for compat (all categories)
    expense_by_category: dict[str, float]  # expenses only
    income_by_category: dict[str, float]   # income only
    monthly: list[MonthlySummary]


class TransactionAISummary(BaseModel):
    narrative: Optional[str] = None
    available: bool


# ── Statement Import ───────────────────────────────────────────────────────────

class StatementImportItem(BaseModel):
    bank_transaction_id: int
    amount: float
    currency: str = "NGN"
    category: str
    description: str
    date: date
    vendor: Optional[str] = None
    type: str = "expense"


class StatementImportRequest(BaseModel):
    items: list[StatementImportItem]
    bank_account_id: Optional[int] = None  # link all saved transactions to this account
    resolution_mode: str = "manual"  # "manual" or "auto" - how to handle duplicates


class StatementImportResult(BaseModel):
    saved: int                   # new transactions created
    reconciled: int              # duplicates linked to existing transactions
    duplicates_flagged: int = 0  # duplicates flagged for manual review
    duplicates_resolved: int = 0 # duplicates auto-resolved
    statement_id: int


# ── LLM Bank Statement Extraction ────────────────────────────────────────────

class LLMBankTransactionItem(BaseModel):
    """Transaction extracted by LLM from bank statement."""
    date: str  # ISO format YYYY-MM-DD
    description: str
    amount: float
    transaction_type: str  # debit | credit
    balance_after: Optional[float] = None
    reference: Optional[str] = None
    vendor: Optional[str] = None
    category_suggested: Optional[str] = None
    confidence: float = 1.0


class LLMBankStatementMetadata(BaseModel):
    """Metadata extracted by LLM."""
    bank_name: str
    account_number: Optional[str] = None
    account_holder: Optional[str] = None
    statement_period_start: Optional[str] = None
    statement_period_end: Optional[str] = None
    opening_balance: Optional[float] = None
    closing_balance: Optional[float] = None
    currency: str = "NGN"
    statement_date: Optional[str] = None


class LLMStatementParseResult(BaseModel):
    """Result of LLM parsing a bank statement."""
    metadata: LLMBankStatementMetadata
    transactions: list[LLMBankTransactionItem]
    extraction_quality: str  # high | medium | low
    validation_issues: list[str] = []


class LLMStatementUploadResult(BaseModel):
    """Response when uploading a bank statement for LLM parsing."""
    statement_id: int
    file_name: str
    bank_name: str
    statement_period_start: Optional[str] = None
    statement_period_end: Optional[str] = None
    transaction_count: int
    extraction_quality: str
    validation_issues: list[str] = []
    metadata: LLMBankStatementMetadata


class LLMStatementImportItem(BaseModel):
    """Item to import from LLM-extracted statement."""
    transaction_index: int  # Index in extracted transactions
    amount: float
    currency: str = "NGN"
    category: str  # Must be valid category
    description: str
    date: date
    vendor: Optional[str] = None
    type: str = "expense"


class LLMStatementImportRequest(BaseModel):
    """Request to import transactions from LLM-extracted statement."""
    statement_id: int
    items: list[LLMStatementImportItem]
    bank_account_id: Optional[int] = None


class LLMStatementImportResult(BaseModel):
    """Result of importing transactions from LLM-extracted statement."""
    saved: int  # New transactions created
    reconciled: int  # Matched with existing transactions
    statement_id: int


# ── Bank Accounts ─────────────────────────────────────────────────────────────


class BankAccountCreate(BaseModel):
    """Create or update a bank account."""
    bank_name: str
    account_holder_name: Optional[str] = None
    account_number: Optional[str] = None
    opening_balance: Optional[float] = None
    opening_balance_date: Optional[date] = None
    current_balance: Optional[float] = None


class BankAccountOut(BaseModel):
    """Bank account for management/CRUD operations."""
    id: int
    bank_name: str
    account_holder_name: Optional[str]
    account_number: Optional[str]
    opening_balance: Optional[float]
    opening_balance_date: Optional[date] = None
    current_balance: Optional[float]
    created_at: datetime

    model_config = {"from_attributes": True}


# ── Bank Statements ───────────────────────────────────────────────────────────

class BankStatementOut(BaseModel):
    id: int
    bank_name: str
    bank_account_id: Optional[int]
    account_last4: Optional[str]
    statement_period_start: Optional[date]
    statement_period_end: Optional[date]
    file_path: Optional[str]  # None for CSV/Excel (parsed from memory)
    file_type: str
    status: str
    opening_balance: Optional[float] = None
    closing_balance: Optional[float] = None
    total_debit: Optional[float] = None
    total_credit: Optional[float] = None
    created_at: datetime
    transaction_count: Optional[int] = None
    matched_count: Optional[int] = None

    model_config = {"from_attributes": True}


class BankTransactionOut(BaseModel):
    id: int
    statement_id: int
    date: date
    description: str
    amount: float
    transaction_type: str
    reference: Optional[str]
    vendor: Optional[str] = None  # Extracted recipient/merchant name
    matched_transaction_id: Optional[int]
    match_status: str
    match_confidence: Optional[float]
    suggested_category: Optional[str] = None
    suggested_type: Optional[str] = None
    created_at: datetime

    model_config = {"from_attributes": True}


class ReconciliationStatus(BaseModel):
    statement_id: int
    total: int
    matched: int
    unmatched: int
    discrepancies: int


class ManualMatchRequest(BaseModel):
    bank_transaction_id: int
    transaction_id: int


# ── Audit Log ─────────────────────────────────────────────────────────────────

class AuditLogOut(BaseModel):
    id: int
    entity_type: str
    entity_id: int
    action: str
    old_values: Optional[Any]
    new_values: Optional[Any]
    timestamp: datetime
    entity_name: Optional[str] = None  # who, for "user" entries

    model_config = {"from_attributes": True}


class SystemLogOut(BaseModel):
    id: int
    level: str
    source: str
    message: str
    detail: Optional[str]
    timestamp: datetime

    model_config = {"from_attributes": True}


# ── Bank Account Reports ──────────────────────────────────────────────────────

class BankAccountReportSummary(BaseModel):
    """Summary report for a bank account - income and expense totals."""
    bank_account_id: int
    bank_name: str
    account_holder_name: Optional[str]
    account_number: Optional[str]
    opening_balance: float  # Balance at start of period (e.g. Dec 31 prior year)
    opening_balance_date: Optional[date] = None  # Date opening_balance was recorded as of
    total_income: float
    total_expense: float
    total_transfer: float  # Inter-account transfers shown separately for reference
    net_amount: float  # opening_balance + income - expense, rolled forward from opening_balance_date
    income_count: int
    expense_count: int  # Includes transfer count
    transfer_count: int  # Subset of expense_count - for reference only
    total_transactions: int
    first_transaction_date: Optional[date]
    last_transaction_date: Optional[date]
    currency: str


class BankAccountReport(BaseModel):
    """Detailed report for a bank account with category breakdown and monthly trends."""
    bank_account_id: int
    bank_name: str
    account_holder_name: Optional[str]
    account_number: Optional[str]
    opening_balance: float
    opening_balance_date: Optional[date] = None  # Date opening_balance was recorded as of
    total_income: float
    total_expense: float
    total_transfer: float
    net_amount: float  # opening_balance + income - expense, rolled forward from opening_balance_date
    income_count: int
    expense_count: int
    transfer_count: int
    total_transactions: int
    expense_by_category: dict[str, float]  # category name -> total amount
    income_by_category: dict[str, float]   # category name -> total amount
    transfer_by_category: dict[str, float]  # category name -> total amount
    monthly_breakdown: dict[str, dict[str, float]]  # YYYY-MM -> {income, expense, transfer}
    first_transaction_date: Optional[date]
    last_transaction_date: Optional[date]
    currency: str


# ── School Profile ────────────────────────────────────────────────────────────

class SchoolProfileIn(BaseModel):
    """Editable text fields of the school profile (logo uploads separately)."""
    name: str
    tagline: Optional[str] = None
    phone: Optional[str] = None
    website: Optional[str] = None
    address: Optional[str] = None
    country: str = "Nigeria"

    @field_validator("name")
    @classmethod
    def name_not_blank(cls, v: str) -> str:
        v = v.strip()
        if not v:
            raise ValueError("Name of institute is required")
        return v


class SchoolProfileOut(BaseModel):
    """Profile as served to the app. `logo` is a ready-to-render data URI
    (data:<mime>;base64,<data>) or None when no logo has been uploaded."""
    name: str
    tagline: Optional[str] = None
    phone: Optional[str] = None
    website: Optional[str] = None
    address: Optional[str] = None
    country: str = "Nigeria"
    logo: Optional[str] = None
    updated_at: Optional[datetime] = None


class AppSettingsOut(BaseModel):
    transaction_splits_enabled: bool = True
    updated_at: Optional[datetime] = None


class AppSettingsUpdate(BaseModel):
    transaction_splits_enabled: bool
