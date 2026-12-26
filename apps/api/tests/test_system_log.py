"""System log: every request and application log line, readable by admins only."""
import logging

import pytest
from fastapi.testclient import TestClient

from main import app
from models import SystemLog
from utils import system_log

logger = logging.getLogger("routers.example")


@pytest.fixture(autouse=True)
def _logging_on(monkeypatch):
    monkeypatch.setattr(system_log, "enabled", True)
    yield
    system_log.flush()  # before the tables are emptied


def entries(db_session):
    system_log.flush()
    return db_session.query(SystemLog).order_by(SystemLog.id).all()


def lines(db_session):
    return [(e.level, e.message.rsplit(" (", 1)[0]) for e in entries(db_session) if e.source == "system"]


def test_every_request_is_recorded_without_its_query_string(admin_client, db_session):
    admin_client.get("/terms/")
    admin_client.get("/no-such-page?token=abc")
    admin_client.post("/auth/login", json={"email": "nobody@example.com", "password": "wrong-password"})

    assert lines(db_session) == [
        ("INFO", "GET /terms/ → 200"),
        ("WARNING", "GET /no-such-page → 404"),
        ("WARNING", "POST /auth/login → 401"),
    ]


def test_preflights_and_health_checks_are_left_out(admin_client, db_session):
    admin_client.options("/terms/")
    admin_client.get("/health")

    assert lines(db_session) == []


def test_application_log_lines_are_recorded(db_session):
    logger.info("Parsed %s transactions", 4)
    logger.debug("statement text")
    logger.error("Payment sync failed")

    assert [(e.level, e.source, e.message) for e in entries(db_session)] == [
        ("INFO", "routers.example", "Parsed 4 transactions"),
        ("ERROR", "routers.example", "Payment sync failed"),
    ]


def test_listing_is_newest_first_and_can_be_filtered_and_paged(platform_admin_client, db_session):
    logger.info("one")
    logger.warning("two")
    logger.info("three")
    system_log.flush()
    system_log.enabled = False  # keep these reads out of the list

    newest = platform_admin_client.get("/system-log", params={"limit": 2}).json()
    older = platform_admin_client.get("/system-log", params={"before_id": newest[-1]["id"]}).json()

    assert [r["message"] for r in newest] == ["three", "two"]
    assert [r["message"] for r in older] == ["one"]
    assert [r["message"] for r in platform_admin_client.get("/system-log?level=WARNING").json()] == ["two"]


def test_tracebacks_keep_the_error_type_and_place_but_not_its_values(db_session):
    secret = "".join(["hunt", "er2"])  # not spelled out, so the quoted source line can't match
    try:
        raise ValueError(f"password={secret}")
    except ValueError:
        logger.exception("Saving failed")

    row = entries(db_session)[0]

    assert "ValueError" in row.detail
    assert "test_system_log.py" in row.detail
    assert secret not in row.detail + row.message


def test_unhandled_request_errors_are_recorded(db_session):
    def boom():
        raise RuntimeError("kaboom")

    app.add_api_route("/_test_boom", boom)
    try:
        response = TestClient(app, raise_server_exceptions=False).get("/_test_boom")
    finally:
        app.router.routes.pop()

    assert response.status_code == 500
    ours = [e for e in entries(db_session) if not e.source.startswith("httpx")]  # the test client's own line
    assert [e.message.rsplit(" (", 1)[0] for e in ours] == [
        "Unhandled error on GET /_test_boom",
        "GET /_test_boom → 500",
    ]


def test_only_the_newest_entries_are_kept(db_session, monkeypatch):
    monkeypatch.setattr(system_log, "MAX_ENTRIES", 3)
    for n in range(5):
        logger.warning("warning %s", n)

    assert [e.message for e in entries(db_session)] == ["warning 2", "warning 3", "warning 4"]


def test_server_start_is_recorded(db_session):
    with TestClient(app):
        pass

    assert "API started" in [e.message for e in entries(db_session)]


def test_only_admins_can_read_it(client):
    assert client.get("/system-log").status_code == 401


def test_null_characters_are_removed(admin_client, db_session):
    admin_client.get("/no%00such")  # Postgres refuses to store NUL
    logger.warning("a\x00b")

    stored = [e.message.rsplit(" (", 1)[0] for e in entries(db_session) if not e.source.startswith("httpx")]

    assert stored == ["GET /nosuch → 404", "ab"]
