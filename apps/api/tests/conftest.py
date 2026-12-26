"""Shared pytest fixtures.

Sets DATABASE_URL/SECRET_KEY before any application module is imported,
since database.py (and code that imports it) reads these env vars exactly
once at import time. Locally this defaults to a throwaway SQLite file so
running pytest never touches the real finance.db; in CI, DATABASE_URL is
already set to point at a Postgres service container before pytest runs,
and os.environ.setdefault below leaves that untouched.
"""
import os
import sys
from pathlib import Path

API_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(API_DIR))

TEST_DB_PATH = Path(__file__).resolve().parent / "test.db"
os.environ.setdefault("DATABASE_URL", f"sqlite:///{TEST_DB_PATH}")
os.environ.setdefault("SECRET_KEY", "test-secret-key")
os.environ.setdefault("OPENROUTER_API_KEY", "test-key-not-real")
os.environ.setdefault("ENABLE_SYSTEM_LOG", "false")   # its writer thread would contend with other tests; test_system_log turns it on
os.environ.setdefault("MAILEROO_API_KEY", "test-key-not-real")
os.environ.setdefault("MAILEROO_FROM_EMAIL", "noreply@test.maileroo.org")

import pytest
from fastapi.testclient import TestClient
from unittest.mock import patch

from database import (
    Base, SessionLocal, engine, initialize_database, _seed_bonus_types,
    _seed_classes, _seed_payment_types, _seed_roles_and_permissions,
)
from main import app
from models import Permission, Role, School, User
from utils.auth import get_authenticated_user, get_current_user, hash_password, pwd_context
from utils.rate_limit import limiter

# Real bcrypt takes ~200 ms a hash and most tests make one, which was nearly all of the run time.
pwd_context.update(bcrypt__rounds=4)

ALL_PERMISSION_KEYS = ["transactions", "banking", "tax", "staff", "inventory", "audit_log", "user_management"]


def _make_role(name: str, permission_keys: list[str]) -> Role:
    """A transient (never added to a session) Role/Permission graph — plain
    attribute access works fine on detached ORM objects, no DB needed, so
    this is enough for require_permission's in-memory permission check."""
    role = Role(id=1, name=name, description=None, is_system=False)
    role.permissions = [Permission(key=k, label=k) for k in permission_keys]
    return role


@pytest.fixture(autouse=True)
def _reset_rate_limiter():
    """slowapi's in-memory store persists across tests in the same process —
    without this, tests hitting rate-limited endpoints (login,
    forgot-password, etc.) multiple times across the suite trip the real
    5/minute limit and fail with no relation to what they're testing."""
    limiter.reset()
    yield


@pytest.fixture(autouse=True)
def _mock_email_sending():
    """No test should make a real Maileroo API call — patch all
    send_* functions at their point of use (routers.auth) by default.
    Tests that want to assert on send behavior re-patch locally, which
    just shadows this one for that `with` block."""
    with (
        patch("routers.auth.send_password_reset_email"),
        patch("routers.auth.send_email_verification_email"),
        patch("routers.auth.send_password_changed_email"),
        patch("routers.auth.send_school_request_email"),
    ):
        yield


@pytest.fixture(scope="session", autouse=True)
def _setup_database():
    # This is the dedicated throwaway test database, so rebuild it once per
    # pytest session. Reusing an old file can preserve rejected/inactive
    # schools and make otherwise independent test runs order dependent.
    Base.metadata.drop_all(bind=engine)
    initialize_database()
    # Keep the canonical first tenant usable even when a previous interrupted
    # test run left registration state behind in the persistent SQLite file.
    with SessionLocal() as session:
        school = session.get(School, 1)
        if school is not None:
            from utils.school_names import normalize_school_name
            school.name = "MLS"
            school.normalized_name = normalize_school_name("MLS")
            school.slug = "mls"
            school.is_active = True
            school.registration_pending = False
            session.commit()
    yield
    Base.metadata.drop_all(bind=engine)
    if engine.dialect.name == "sqlite" and TEST_DB_PATH.exists():
        TEST_DB_PATH.unlink()


@pytest.fixture(autouse=True)
def _clean_tables():
    """Truncate every table between tests so they don't see each other's data.
    Restore the tenant's role templates and default bonus, class, and payment
    types after cleanup so registration and feature tests start from a usable
    school baseline."""
    yield
    with engine.begin() as connection:
        for table in reversed(Base.metadata.sorted_tables):
            if table.name == "schools":
                continue
            connection.execute(table.delete())
    # Role rows are tenant templates used by registration and role endpoints.
    # They are removed by the table cleanup just like test-created data.
    _seed_roles_and_permissions()
    _seed_bonus_types()
    _seed_classes()
    _seed_payment_types()


@pytest.fixture
def db_session():
    session = SessionLocal()
    try:
        yield session
    finally:
        session.close()


def _fake_current_user() -> User:
    """Stand-in for get_current_user — every router except auth.py now
    requires a specific permission, so the `client` fixture authenticates as
    this fake user (an "Accountant" — every permission except
    user_management, matching the old is_admin=False baseline every
    non-admin-specific test in this suite already assumes) rather than every
    existing test needing real login."""
    user = User(
        id=1,
        email="test@example.com",
        hashed_password=hash_password("test-password-123"),
        full_name="Test User",
        is_active=True,
    )
    user.role = _make_role("Accountant", [k for k in ALL_PERMISSION_KEYS if k != "user_management"])
    return user


def _fake_admin_user() -> User:
    """Stand-in for get_current_user, admin variant (every permission,
    including user_management) — require_permission depends on
    get_current_user, so overriding get_current_user alone is enough for
    both to see this identity."""
    user = User(
        id=1,
        email="admin@example.com",
        hashed_password=hash_password("test-password-123"),
        full_name="Test Admin",
        is_active=True,
    )
    user.role = _make_role("Admin", ALL_PERMISSION_KEYS)
    return user


@pytest.fixture
def client():
    app.dependency_overrides[get_current_user] = _fake_current_user
    try:
        yield TestClient(app)
    finally:
        app.dependency_overrides.pop(get_current_user, None)


@pytest.fixture
def admin_client():
    app.dependency_overrides[get_current_user] = _fake_admin_user
    try:
        yield TestClient(app)
    finally:
        app.dependency_overrides.pop(get_current_user, None)


@pytest.fixture
def platform_admin_client():
    """Authenticate the application-owner-only routes without tenant context."""
    user = User(
        id=1,
        email="owner@example.com",
        hashed_password=hash_password("test-password-123"),
        full_name="Application Owner",
        is_active=True,
        is_platform_admin=True,
    )
    app.dependency_overrides[get_authenticated_user] = lambda: user
    try:
        yield TestClient(app)
    finally:
        app.dependency_overrides.pop(get_authenticated_user, None)


@pytest.fixture
def anon_client():
    """A client with no auth override — for tests that specifically verify
    unauthenticated requests are rejected."""
    return TestClient(app)
