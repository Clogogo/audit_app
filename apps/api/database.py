import logging
import os
import re
from pathlib import Path

from sqlalchemy import create_engine, inspect, text, Boolean
from sqlalchemy.schema import CreateTable
from sqlalchemy.orm import DeclarativeBase, sessionmaker

logger = logging.getLogger(__name__)

# Production: set DATABASE_URL (e.g. Render managed Postgres) for a real,
# persistent database. Local/dev default: SQLite file on disk, no external
# database needed. SQLAlchemy abstracts the engine, so the rest of the app
# (models, queries, routers) is identical either way.
_database_url = os.getenv("DATABASE_URL")

if _database_url:
    # Render/Heroku-style URLs use the legacy "postgres://" scheme;
    # SQLAlchemy 1.4+ requires "postgresql://".
    if _database_url.startswith("postgres://"):
        _database_url = _database_url.replace("postgres://", "postgresql://", 1)
    DATABASE_URL = _database_url
    connect_args = {}
else:
    BASE_DIR = Path(__file__).resolve().parents[2]
    DB_DIRECTORY = Path(os.getenv("DB_PATH", str(BASE_DIR)))
    if not DB_DIRECTORY.exists() or not os.access(DB_DIRECTORY, os.W_OK):
        DB_DIRECTORY = Path("/tmp")
    DB_DIRECTORY.mkdir(parents=True, exist_ok=True)
    DATABASE_URL = f"sqlite:///{DB_DIRECTORY / 'finance.db'}"
    connect_args = {"check_same_thread": False, "timeout": 30}

logger.info(f"Using database engine: {DATABASE_URL.split('://')[0]}")  # never log credentials

engine = create_engine(
    DATABASE_URL,
    connect_args=connect_args,
    pool_pre_ping=True,  # Neon drops idle connections; test each pooled one before use and reconnect if dead
    echo=os.getenv("SQL_ECHO", "False") == "True",
)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


class Base(DeclarativeBase):
    pass


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def initialize_database() -> None:
    """Create tables and add missing columns. Works against SQLite or Postgres —
    every statement here is standard SQL supported by both engines."""

    from models import Base  # Imported lazily so model registration is complete.

    Base.metadata.create_all(bind=engine)

    schema_updates = {
        "schools": [
            "normalized_name VARCHAR(200)",
            "registration_pending BOOLEAN NOT NULL DEFAULT FALSE",
        ],
        "transactions": [
            "bank VARCHAR(200)",
            "bank_account_id INTEGER REFERENCES bank_accounts(id) ON DELETE SET NULL",
            "is_potential_duplicate INTEGER DEFAULT 0",
            "duplicate_of_id INTEGER REFERENCES transactions(id) ON DELETE SET NULL",
            "duplicate_reviewed INTEGER DEFAULT 0",
            "duplicate_confidence FLOAT",
            "split_parent_id INTEGER REFERENCES transactions(id) ON DELETE CASCADE",
        ],
        "bank_transactions": [
            "suggested_category VARCHAR(100)",
            "suggested_type VARCHAR(20)",
            "vendor VARCHAR(200)",
        ],
        "staff_loans": [
            "deduction_rate REAL DEFAULT 0.5",
            "staff_id INTEGER REFERENCES staff(id) ON DELETE SET NULL",
        ],
        "staff": [
            "pension_annual FLOAT DEFAULT 0 NOT NULL",
            "nhf_annual FLOAT DEFAULT 0 NOT NULL",
            "nhis_annual FLOAT DEFAULT 0 NOT NULL",
            "life_insurance_annual FLOAT DEFAULT 0 NOT NULL",
            "home_loan_interest_annual FLOAT DEFAULT 0 NOT NULL",
            "rent_annual FLOAT DEFAULT 0 NOT NULL",
            "start_date DATE",
            "end_date DATE",
        ],
        "payroll_entries": [
            "bonus REAL DEFAULT 0.0",
            "advance_deduction REAL DEFAULT 0.0",
        ],
        "staff_loan_payments": [
            "transaction_id INTEGER REFERENCES transactions(id) ON DELETE SET NULL",
        ],
        "bank_statements": [
            "opening_balance DOUBLE PRECISION",   # not REAL: that is 4-byte on Postgres and would blur kobo
            "closing_balance DOUBLE PRECISION",
            "total_debit DOUBLE PRECISION",
            "total_credit DOUBLE PRECISION",
        ],
        "bank_accounts": [
            "opening_balance REAL",
            "opening_balance_date DATE",
            "current_balance REAL",
        ],
        "advance_payments": [
            "remaining_amount REAL DEFAULT 0.0",
        ],
        "classes": [
            "teacher_id INTEGER",
        ],
        "student_payments": [
            "receipt_number VARCHAR(30)",
            "receipt_data TEXT",
            "receipt_mime VARCHAR(50)",
            "payment_type VARCHAR(30) DEFAULT 'school_fee'",
            "charge_id INTEGER",
            "family_id INTEGER",
        ],
        "enrollments": [
            "discount_type VARCHAR(10)",
            "discount_value REAL",
            "discount_charge_ids TEXT",
        ],
        "terms": [
            "closing_date DATE",
            "term_number INTEGER",
            "academic_year INTEGER",
        ],
        "teacher_bonuses": [
            "frequency VARCHAR(20) DEFAULT 'onetime'",
            "end_year INTEGER",
            "end_month INTEGER",
        ],
        "school_loans": [
            "total_interest_due REAL NOT NULL DEFAULT 0.0",
            "transaction_id INTEGER REFERENCES transactions(id) ON DELETE SET NULL",
        ],
        "users": [
            "is_admin BOOLEAN NOT NULL DEFAULT FALSE",
            "is_platform_admin BOOLEAN NOT NULL DEFAULT FALSE",
            "email_verified BOOLEAN NOT NULL DEFAULT TRUE",
            "role_id INTEGER REFERENCES roles(id) ON DELETE SET NULL",
        ],
        "stock_movements": [
            "unit_cost FLOAT",
        ],
    }

    tenant_tables = (
        "roles", "uploaded_files", "transactions", "bank_statements", "bank_transactions", "bank_accounts",
        "assets", "staff", "staff_loans", "staff_loan_payments", "advance_payments", "school_loans",
        "school_loan_payments", "payroll_entries", "teacher_bonuses", "bonus_types", "terms", "classes",
        "payment_types", "charges", "students", "enrollments", "student_payments", "families",
        "family_members", "rejected_matches", "inventory_items", "stock_requests", "stock_movements",
        "school_profile", "app_settings", "audit_logs", "idempotency_keys", "account_mappings",
        "payroll_reconciliations", "library_books", "book_loans", "chart_accounts",
    )
    for table_name in tenant_tables:
        schema_updates.setdefault(table_name, []).append("school_id INTEGER NOT NULL DEFAULT 1")

    inspector = inspect(engine)
    existing_tables = set(inspector.get_table_names())
    with engine.connect() as connection:
        # NOTE: table/column identifiers interpolated into raw SQL below come
        # only from the hardcoded literals above (schema_updates, bool_columns)
        # or from existing_tables/inspector.get_columns() — never from request
        # input. SQL identifiers can't be parameterized via bind params, so
        # this f-string pattern is the normal way to build DDL; just never
        # feed it a value that traces back to a user-supplied string.

        # Migrate staff_loans: drop legacy monthly_deduction (NOT NULL) → use deduction_rate
        if "staff_loans" in existing_tables:
            sl_cols = {col["name"] for col in inspector.get_columns("staff_loans")}
            if "monthly_deduction" in sl_cols:
                connection.execute(text("""
                    CREATE TABLE IF NOT EXISTS staff_loans_new (
                        id INTEGER NOT NULL,
                        employee_name VARCHAR(200) NOT NULL,
                        loan_amount FLOAT NOT NULL,
                        deduction_rate REAL DEFAULT 0.5,
                        deduction_start DATE NOT NULL,
                        notes TEXT,
                        is_active INTEGER NOT NULL DEFAULT 1,
                        created_at DATETIME NOT NULL,
                        updated_at DATETIME NOT NULL,
                        PRIMARY KEY (id)
                    )
                """))
                connection.execute(text("""
                    INSERT INTO staff_loans_new
                    SELECT id, employee_name, loan_amount,
                           COALESCE(deduction_rate, 0.5),
                           deduction_start, notes, is_active, created_at, updated_at
                    FROM staff_loans
                """))
                connection.execute(text("DROP TABLE staff_loans"))
                connection.execute(text("ALTER TABLE staff_loans_new RENAME TO staff_loans"))
                connection.execute(text(
                    "CREATE INDEX IF NOT EXISTS ix_staff_loans_id ON staff_loans (id)"
                ))
                connection.commit()

        for table_name, column_definitions in schema_updates.items():
            if table_name not in existing_tables:
                continue
            existing_columns = {column["name"] for column in inspector.get_columns(table_name)}

            for column_definition in column_definitions:
                column_name = column_definition.split()[0]
                if column_name in existing_columns:
                    continue

                connection.execute(text(f"ALTER TABLE {table_name} ADD COLUMN {column_definition}"))

        # Commit the column migrations above before the guarded block below,
        # which can roll back — on Postgres, a bare execute() autobegins one
        # open transaction that persists until commit/rollback, so without
        # this, a rollback() in the except clause below would silently
        # discard every ALTER TABLE ADD COLUMN already run in this same
        # call, for every table, not just undo the failed index creation.
        # (SQLite auto-commits DDL per-statement, so this only bites Postgres
        # — which is exactly where it matters, since that's production.)
        connection.commit()

        connection.execute(text(
            "CREATE INDEX IF NOT EXISTS ix_transactions_split_parent_id ON transactions (split_parent_id)"
        ))
        connection.commit()

        if "student_payments" in existing_tables:
            connection.execute(text(
                "CREATE UNIQUE INDEX IF NOT EXISTS uq_student_payments_receipt_number "
                "ON student_payments (school_id, receipt_number)"
            ))
            connection.commit()

        # Backstop the app-layer duplicate-transaction-link check on school
        # loans with a real DB constraint (nullable unique — multiple NULLs
        # are always allowed, only non-null values must be distinct). Guarded
        # because an index creation fails outright if any duplicates already
        # slipped in before the app-layer check existed; in that case, skip
        # and log rather than block every future app startup on stale data.
        if "school_loans" in existing_tables:
            try:
                connection.execute(text(
                    "CREATE UNIQUE INDEX IF NOT EXISTS ix_school_loans_transaction_id_unique "
                    "ON school_loans (transaction_id)"
                ))
                connection.commit()
            except Exception:
                connection.rollback()
                logger.warning(
                    "Could not create unique index on school_loans.transaction_id — "
                    "likely pre-existing duplicate transaction links; app-layer check still applies."
                )

        connection.execute(
            text("UPDATE transactions SET currency = 'NGN' WHERE currency = 'USD' OR currency IS NULL")
        )
        # Backfill remaining_amount = amount for any advance rows that existed
        # before the remaining_amount column was added (they'd have the column
        # default of 0.0, making them invisible to _advance_deduction_for_month).
        # Use :val so SQLAlchemy adapts the bool correctly for both Postgres
        # (boolean column) and SQLite (integer 0/1).
        connection.execute(text(
            "UPDATE advance_payments SET remaining_amount = amount "
            "WHERE remaining_amount = 0 AND is_recovered = :val"
        ), {"val": False})
        connection.commit()

        # Postgres only: columns that were created as INTEGER (back when the
        # models declared Integer for booleans) need converting to a real
        # boolean type, otherwise psycopg2 sends `true`/`false` literals for
        # Python bool assignments and Postgres rejects them against an
        # integer column. SQLite has no real column types to fix — it already
        # stores these as 0/1 either way, so this is a no-op there.
        if engine.dialect.name == "postgresql":
            bool_columns = [
                ("users", "is_active"),
                ("users", "email_verified"),
                ("schools", "registration_pending"),
                ("transactions", "is_potential_duplicate"),
                ("transactions", "duplicate_reviewed"),
                ("staff", "is_active"),
                ("staff_loans", "is_active"),
                ("school_loans", "is_active"),
                ("payroll_entries", "is_paid"),
            ]
            for table_name, column_name in bool_columns:
                if table_name not in existing_tables:
                    continue
                col_info = next(
                    (c for c in inspector.get_columns(table_name) if c["name"] == column_name),
                    None,
                )
                if col_info is None or isinstance(col_info["type"], Boolean):
                    continue
                connection.execute(text(
                    f"ALTER TABLE {table_name} ALTER COLUMN {column_name} "
                    f"TYPE boolean USING ({column_name} <> 0)"
                ))
            connection.commit()

    _migrate_school_names()
    _migrate_school_scoped_uniques()
    _migrate_school_singletons()
    _seed_default_school()
    _seed_roles_and_permissions()
    _seed_default_memberships()
    _seed_bonus_types()
    _seed_classes()
    _seed_payment_types()


def _migrate_school_scoped_uniques() -> None:
    """Replace legacy globally unique school codes with per-school keys."""
    from models import Base

    scoped_keys = {
        "roles": (("name",), "uq_role_school_name"),
        "classes": (("code",), "uq_class_school_code"),
        "payment_types": (("key",), "uq_payment_type_school_key"),
        "bonus_types": (("key",), "uq_bonus_type_school_key"),
        "inventory_items": (("sku",), "uq_inventory_item_school_sku"),
        "idempotency_keys": (("key",), "uq_idempotency_school_key"),
        "chart_accounts": (("code",), "uq_chart_account_school_code"),
        "account_mappings": (("category", "tx_type"), "uq_account_mapping_school_category_type"),
        "payroll_reconciliations": (("period_year", "period_month"), "uq_payroll_reconciliation_school_period"),
    }
    inspector = inspect(engine)
    present = set(inspector.get_table_names())
    legacy: set[str] = set()
    for table_name, (value_columns, _new_index) in scoped_keys.items():
        if table_name not in present:
            continue
        for constraint in inspector.get_unique_constraints(table_name):
            if constraint.get("column_names") == list(value_columns):
                legacy.add(table_name)
                break

    if engine.dialect.name == "sqlite" and legacy:
        # SQLite cannot drop a table-level UNIQUE constraint. Rebuild only
        # affected tables from current metadata, preserving all row IDs/data.
        with engine.connect() as connection:
            connection.exec_driver_sql("PRAGMA foreign_keys=OFF")
            connection.commit()
            for table_name in legacy:
                source = Base.metadata.tables[table_name]
                temporary = f"{table_name}_school_scope_new"
                ddl = str(CreateTable(source).compile(dialect=engine.dialect))
                ddl = re.sub(
                    rf"(?im)^CREATE TABLE\s+{re.escape(table_name)}\b",
                    f"CREATE TABLE {temporary}",
                    ddl.lstrip(),
                    count=1,
                )
                columns = [column.name for column in source.columns]
                quoted = ", ".join(engine.dialect.identifier_preparer.quote(name) for name in columns)
                with connection.begin():
                    connection.execute(text(f"DROP TABLE IF EXISTS {temporary}"))
                    connection.execute(text(ddl))
                    connection.execute(text(
                        f"INSERT INTO {temporary} ({quoted}) SELECT {quoted} FROM {table_name}"
                    ))
                    connection.execute(text(f"DROP TABLE {table_name}"))
                    connection.execute(text(f"ALTER TABLE {temporary} RENAME TO {table_name}"))
                    for index in source.indexes:
                        index.create(connection, checkfirst=True)
            connection.exec_driver_sql("PRAGMA foreign_keys=ON")
            connection.commit()
        inspector = inspect(engine)

    with engine.begin() as connection:
        for table_name, (value_columns, index_name) in scoped_keys.items():
            if table_name not in set(inspector.get_table_names()):
                continue
            if engine.dialect.name == "postgresql":
                for constraint in inspector.get_unique_constraints(table_name):
                    if constraint.get("column_names") == list(value_columns) and constraint.get("name"):
                        quoted_constraint = engine.dialect.identifier_preparer.quote(constraint["name"])
                        connection.execute(text(f"ALTER TABLE {table_name} DROP CONSTRAINT {quoted_constraint}"))
            for index in inspector.get_indexes(table_name):
                if index.get("unique") and index.get("column_names") == list(value_columns):
                    quoted_index = engine.dialect.identifier_preparer.quote(index["name"])
                    connection.execute(text(f"DROP INDEX IF EXISTS {quoted_index}"))
            scoped_columns = ", ".join(("school_id", *value_columns))
            connection.execute(text(f"CREATE UNIQUE INDEX IF NOT EXISTS {index_name} ON {table_name} ({scoped_columns})"))


def _migrate_school_singletons() -> None:
    """Enforce one profile and one settings row per school where data allows."""
    for table_name, index_name in (
        ("school_profile", "uq_school_profile_school_id"),
        ("app_settings", "uq_app_settings_school_id"),
    ):
        if table_name not in set(inspect(engine).get_table_names()):
            continue
        with engine.connect() as connection:
            duplicates = connection.execute(text(
                f"SELECT school_id, COUNT(*) FROM {table_name} "
                "GROUP BY school_id HAVING COUNT(*) > 1 LIMIT 1"
            )).first()
            if duplicates:
                # Preserve existing rows for manual cleanup instead of
                # deleting school data during startup. The ORM model
                # constraint still protects fresh databases.
                logger.warning(
                    "Cannot add %s because school_id %s has duplicate rows; "
                    "clean up that school's %s records to enable the constraint.",
                    index_name, duplicates[0], table_name,
                )
                continue
            connection.execute(text(
                f"CREATE UNIQUE INDEX IF NOT EXISTS {index_name} ON {table_name} (school_id)"
            ))
            connection.commit()


def _migrate_school_names() -> None:
    """Backfill and uniquely index the normalized school-name lookup key."""
    from utils.school_names import normalize_school_name

    with engine.begin() as connection:
        rows = connection.execute(text("SELECT id, name FROM schools")).all()
        normalized_by_name: dict[str, list[tuple[int, str]]] = {}
        for school_id, name in rows:
            normalized = normalize_school_name(name or "")
            normalized_by_name.setdefault(normalized, []).append((school_id, name or ""))

        duplicates = [entries for entries in normalized_by_name.values() if len(entries) > 1]
        if duplicates:
            details = "; ".join(
                ", ".join(f"id={school_id} name={name!r}" for school_id, name in entries)
                for entries in duplicates
            )
            raise RuntimeError(
                "Duplicate school names must be reconciled before startup can enforce uniqueness: "
                + details
            )

        for school_id, name in rows:
            normalized = normalize_school_name(name or "")
            connection.execute(
                text("UPDATE schools SET normalized_name = :normalized WHERE id = :school_id"),
                {"normalized": normalized, "school_id": school_id},
            )
        connection.execute(text(
            "CREATE UNIQUE INDEX IF NOT EXISTS uq_schools_normalized_name ON schools (normalized_name)"
        ))


# One (key, label) per app section — a fixed set defined by the app's own
# nav structure, not admin-creatable, unlike Role which is fully editable.
_PERMISSION_SEEDS = [
    ("transactions", "Transactions"),
    ("banking", "Banking"),
    ("tax", "Tax & Compliance"),
    ("staff", "Staff & Payroll"),
    ("inventory", "Inventory"),
    ("audit_log", "Audit Log"),
    ("user_management", "User Management"),
]


def _seed_default_school() -> None:
    """Preserve the single-school installation as the first tenant."""
    from models import School, SchoolProfile
    from utils.school_names import clean_school_name, normalize_school_name

    with SessionLocal() as session:
        session.info["school_id"] = 1
        if session.get(School, 1) is None:
            profile = session.query(SchoolProfile).first()
            name = clean_school_name(profile.name or "") if profile else ""
            school_name = name or "Default School"
            session.add(School(
                id=1, name=school_name, normalized_name=normalize_school_name(school_name),
                slug="default-school",
            ))
            session.commit()
        if engine.dialect.name == "postgresql":
            # an explicit id does not advance the sequence: the next school would collide
            session.execute(text(
                "SELECT setval(pg_get_serial_sequence('schools', 'id'), (SELECT MAX(id) FROM schools))"
            ))
            session.commit()


def _seed_default_memberships() -> None:
    """Move a single-school installation's users into school 1. Runs once: after
    any membership exists, a user without one in school 1 belongs elsewhere."""
    from models import Role, SchoolMembership, User

    with SessionLocal() as session:
        session.info["school_id"] = None
        if session.query(SchoolMembership.id).first() is not None:
            return
        session.info["school_id"] = 1
        staff = session.query(Role).filter(Role.name == "Staff").first()
        accountant = session.query(Role).filter(Role.name == "Accountant").first()
        fallback_role = staff or accountant
        if fallback_role is None:
            return
        for user in session.query(User).all():
            session.add(SchoolMembership(school_id=1, user_id=user.id, role_id=user.role_id or fallback_role.id))
        session.commit()


# name, description, is_system, permission keys (None: every one except those listed)
_ROLE_SEEDS = [
    ("Admin", "Full access to every section, including User Management.", True, set()),
    ("Accountant", "Full access to financial data; cannot manage users or roles.", False, {"user_management"}),
    ("Staff", "Dashboard only by default — grant sections as needed.", False, None),
]


def _add_roles(session, existing: set[str], permissions_by_key: dict) -> None:
    from models import Role

    for name, description, is_system, excluded in _ROLE_SEEDS:
        if name not in existing:
            role = Role(name=name, description=description, is_system=is_system)
            role.permissions = [] if excluded is None else [
                p for key, p in permissions_by_key.items() if key not in excluded]
            session.add(role)


def seed_new_school(session) -> dict:
    """Default roles, bonus types, classes and fee types for the school the
    session is scoped to. Fixed templates, never another school's rows. Does not
    commit. Returns the roles by name."""
    from models import Permission, Role

    _add_roles(session, set(), {p.key: p for p in session.query(Permission).all()})
    _add_bonus_types(session)
    _add_classes(session)
    _add_payment_types(session)
    session.flush()
    return {role.name: role for role in session.query(Role).all()}


def _grant_later_permissions(session, permissions_by_key: dict) -> None:
    """A permission added after a school was set up still reaches its Admin and
    Accountant roles, once: what a school later removes stays removed. Additive
    only; Staff never gains access by itself."""
    from models import Role

    scope = session.info.get("school_id", 1)
    session.info["school_id"] = None
    excluded_by_name = {name: excluded for name, _, _, excluded in _ROLE_SEEDS if excluded is not None}
    for role in session.query(Role).filter(Role.name.in_(excluded_by_name)):
        for key, permission in permissions_by_key.items():
            if key not in excluded_by_name[role.name] and permission not in role.permissions:
                role.permissions.append(permission)
    session.commit()
    session.info["school_id"] = scope


def _seed_roles_and_permissions() -> None:
    """Idempotent permission/role seed, plus a one-time migration of any
    user that doesn't have a role yet. Uses the ORM (not raw connection.text)
    since a role's permission set is a real object graph, not a flat
    column — imported lazily, same reason as the `from models import Base`
    import above: model registration must already be complete.
    """
    from models import Permission, Role, SchoolMembership, User

    with SessionLocal() as session:
        existing_perm_keys = {p.key for p in session.query(Permission).all()}
        new_keys = [key for key, _ in _PERMISSION_SEEDS if key not in existing_perm_keys]
        for key, label in _PERMISSION_SEEDS:
            if key in new_keys:
                session.add(Permission(key=key, label=label))
        session.flush()

        permissions_by_key = {p.key: p for p in session.query(Permission).all()}

        existing_role_names = {r.name for r in session.query(Role).all()}
        # The Role table itself didn't exist before this feature — an empty
        # table means this is the very first time this code has ever run
        # against this database. Only THAT run is allowed to cut legacy
        # is_admin users over automatically (see below); every later restart
        # must leave a fresh registration's role_id alone.
        is_first_ever_run = not existing_role_names

        _add_roles(session, existing_role_names, permissions_by_key)
        session.flush()
        # committed together with the grant below, so a crash cannot leave a new permission ungranted
        _grant_later_permissions(session, {key: permissions_by_key[key] for key in new_keys})

        admin_role = session.query(Role).filter(Role.name == "Admin").first()
        accountant_role = session.query(Role).filter(Role.name == "Accountant").first()

        # One-time legacy cutover, first run only: any user that predates the
        # Role table gets Admin (if is_admin was already set) or Accountant
        # (everyone else — matches their current defacto full financial
        # access, since is_admin was the only thing previously gating
        # anything). A user who registers on any LATER run must keep
        # role_id = NULL until an admin explicitly assigns one — they must
        # never be silently upgraded to Accountant just because the server
        # restarted.
        if is_first_ever_run:
            legacy_users = session.query(User).filter(User.role_id.is_(None)).all()
            for user in legacy_users:
                user.role_id = admin_role.id if user.is_admin else accountant_role.id
            if legacy_users:
                session.commit()

        # BOOTSTRAP_ADMIN_EMAIL: only fires while nobody holds the Admin role
        # yet — permanently inert afterward, admins can freely reassign
        # roles (including their own) via the Role/User Management UI
        # without this migration fighting them.
        bootstrap_admin_email = os.getenv("BOOTSTRAP_ADMIN_EMAIL")
        if bootstrap_admin_email:
            admin_holder_count = session.query(User).filter(User.role_id == admin_role.id).count()
            if admin_holder_count == 0:
                target = session.query(User).filter(User.email == bootstrap_admin_email).first()
                if target:
                    target.role_id = admin_role.id
                    target.is_active = True  # nobody else could enable it
                    membership = session.query(SchoolMembership).filter_by(
                        school_id=1, user_id=target.id,
                    ).first()
                    if membership:
                        membership.role_id = admin_role.id
                        membership.is_active = True
                    session.commit()


# The original six bonus schemes, now seeded as real admin-editable rows
# instead of a hardcoded list (see routers/teacher_bonuses.py) — key,
# label, basis_is_salary, default_percentage. All use calculation_method
# "percentage"; a brand new "flat_amount" type is only ever created
# through the UI, never seeded.
_BONUS_TYPE_SEEDS = [
    ("performance", "Performance Bonus", True, 10.0,
     "Class average 80%+ — reviewed termly"),
    ("punctuality", "Punctuality & Classroom Management Bonus", True, 5.0,
     "Rated EXCELLENT for punctuality and classroom conduct"),
    ("student_referral", "Student Referral Bonus", False, 10.0,
     "% of the referred student's fee — paid after their first full term"),
    ("teacher_referral", "Teacher Referral Bonus", True, 20.0,
     "One-time — the referred teacher was hired and stayed"),
    ("loyalty", "Loyalty Bonus", True, 10.0,
     "End of session — full attendance and consistent performance, any staff member"),
    ("annual_high_performance", "Annual High Performance Bonus", True, 0.0,
     "Dynamic 0-100%, set by management at end of session"),
]


def _add_bonus_types(session) -> None:
    from models import BonusType

    existing_keys = {b.key for b in session.query(BonusType).all()}
    for key, label, basis_is_salary, default_percentage, description in _BONUS_TYPE_SEEDS:
        if key not in existing_keys:
            session.add(BonusType(
                key=key, label=label, description=description,
                calculation_method="percentage",
                basis_is_salary=basis_is_salary,
                default_percentage=default_percentage,
            ))


def _seed_bonus_types(school_id: int = 1) -> None:
    """Idempotent — only inserts keys that don't exist yet, same shape as
    _seed_roles_and_permissions(). Safe to run on every startup; never
    touches a row an admin has since edited or retired."""
    with SessionLocal() as session:
        session.info["school_id"] = school_id
        _add_bonus_types(session)
        session.commit()


_CLASS_SEEDS = [
    ("PS", "Pre-School"), ("K", "Kindergarten"),
    ("N1", "Nursery 1"), ("N2", "Nursery 2"),
    ("B1", "Basic 1"), ("B2", "Basic 2"), ("B3", "Basic 3"),
    ("B4", "Basic 4"), ("B5", "Basic 5"), ("B6", "Basic 6"),
    ("J1", "JSS 1"), ("J2", "JSS 2"), ("J3", "JSS 3"),
    ("S1", "SSS 1"), ("S2", "SSS 2"), ("S3", "SSS 3"),
]


def _add_classes(session) -> None:
    """Fills an empty class list. Admins can rename, re-code, retire or add
    classes afterward, so a list with anything in it is not topped up."""
    from models import Class

    if session.query(Class).first() is None:
        session.add_all([Class(code=code, name=name) for code, name in _CLASS_SEEDS])
    else:
        _rename_primary_to_basic(session)


def _seed_classes(school_id: int = 1) -> None:
    with SessionLocal() as session:
        session.info["school_id"] = school_id
        _add_classes(session)
        session.commit()


def _rename_primary_to_basic(session) -> None:
    """The school calls Primary 1-6 "Basic". The code follows too where nothing
    refers to it yet; otherwise it has to stay."""
    from models import Class, Family, LibraryBook
    from utils.student_codes import class_codes_in_use

    used = class_codes_in_use(session) | {prefix for (prefix,) in session.query(Family.prefix)}
    used |= {code for (code,) in session.query(Class.code)}
    for n in range(1, 7):
        old, new = f"Primary {n}", f"Basic {n}"
        klass = session.query(Class).filter(Class.code == f"P{n}", Class.name == old).first()
        if not klass:
            continue
        klass.name = new
        if f"P{n}" not in class_codes_in_use(session) and f"B{n}" not in used:
            klass.code = f"B{n}"
        session.query(LibraryBook).filter(LibraryBook.class_level == old).update({"class_level": new})


_PAYMENT_TYPE_SEEDS = [
    ("school_fee", "School Fee"),
    ("lesson_fee", "Lesson Fee"),
    ("party_money", "Party Money"),
    ("book_money", "Book Money"),
]


def _add_payment_types(session) -> None:
    """The payment types admins used to have hardcoded. Admins can add more via
    the Payment Types CRUD endpoints."""
    from models import PaymentType

    existing_keys = {p.key for p in session.query(PaymentType).all()}
    for key, label in _PAYMENT_TYPE_SEEDS:
        if key not in existing_keys:
            session.add(PaymentType(key=key, label=label))


def _seed_payment_types(school_id: int = 1) -> None:
    with SessionLocal() as session:
        session.info["school_id"] = school_id
        _add_payment_types(session)
        session.commit()
