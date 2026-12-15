"""System log: server warnings and errors, readable by admins only."""
import logging

from fastapi.testclient import TestClient

from main import app
from models import SystemLog
from utils import system_log

logger = logging.getLogger("routers.example")


def test_warnings_are_recorded_and_listed_newest_first(admin_client):
    logger.warning("Mail provider slow")
    logger.error("Payment sync failed for term %s", 2)
    logger.info("not interesting")

    rows = admin_client.get("/system-log").json()

    assert [(r["level"], r["message"]) for r in rows] == [
        ("ERROR", "Payment sync failed for term 2"),
        ("WARNING", "Mail provider slow"),
    ]
    assert rows[0]["source"] == "routers.example"
    assert admin_client.get("/system-log", params={"level": "WARNING"}).json()[0]["message"] == "Mail provider slow"


def test_tracebacks_keep_the_error_type_and_place_but_not_its_values(db_session):
    secret = "".join(["hunt", "er2"])  # not spelled out, so the quoted source line can't match
    try:
        raise ValueError(f"password={secret}")
    except ValueError:
        logger.exception("Saving failed")

    row = db_session.query(SystemLog).one()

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
    assert db_session.query(SystemLog).one().message == "Unhandled error on GET /_test_boom"


def test_only_the_newest_entries_are_kept(db_session, monkeypatch):
    monkeypatch.setattr(system_log, "MAX_ENTRIES", 3)
    for n in range(5):
        logger.warning("warning %s", n)

    messages = [r.message for r in db_session.query(SystemLog).order_by(SystemLog.id)]

    assert messages == ["warning 2", "warning 3", "warning 4"]


def test_only_admins_can_read_it(client):
    assert client.get("/system-log").status_code == 403


def test_changes_and_failed_requests_are_recorded_but_successful_reads_are_not(admin_client, db_session):
    admin_client.get("/system-log")
    admin_client.get("/no-such-page?token=abc")
    admin_client.post("/auth/login", json={"email": "nobody@example.com", "password": "wrong-password"})

    rows = [(r.level, r.message.rsplit(" (", 1)[0]) for r in db_session.query(SystemLog).order_by(SystemLog.id)]

    assert rows == [("WARNING", "GET /no-such-page → 404"), ("WARNING", "POST /auth/login → 401")]


def test_successful_changes_are_recorded_as_info(admin_client, db_session):
    created = admin_client.post(
        "/terms/", json={"name": "Log test term", "start_date": "2026-09-14", "end_date": "2026-12-11"}
    )
    assert created.is_success, created.text

    row = db_session.query(SystemLog).one()

    assert (row.level, row.source) == ("INFO", "system")
    assert row.message.startswith(f"POST /terms/ → {created.status_code}")


def test_server_start_is_recorded(db_session):
    with TestClient(app):
        pass

    assert [r.message for r in db_session.query(SystemLog)] == ["API started"]
