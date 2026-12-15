"""Stores the application's logs, one entry per request included, for the System Log page.

Writing happens on a background thread so requests never wait for the database."""
import logging
import os
import queue
import threading
import traceback
from datetime import datetime

from sqlalchemy import func

from database import SessionLocal
from models import SystemLog

MAX_ENTRIES = 20_000
# sqlalchemy: writing an entry would log again. passlib.handlers.bcrypt: a harmless version
# warning on every start. uvicorn.access: duplicates our request lines and keeps query strings.
IGNORED = ("sqlalchemy", "passlib.handlers.bcrypt", "uvicorn.access")

enabled = os.getenv("ENABLE_SYSTEM_LOG", "true").lower() != "false"
_pending: queue.Queue = queue.Queue(maxsize=10_000)  # full means the database is down; drop, don't block
_writer: threading.Thread | None = None

requests = logging.getLogger("system")


def _safe_traceback(exc_info) -> str:
    """Where it failed and the exception type. The exception's own message is
    left out: database errors quote the values they were given."""
    exc_type, _, tb = exc_info
    return "".join(traceback.format_tb(tb)) + exc_type.__name__


class DatabaseLogHandler(logging.Handler):
    def emit(self, record: logging.LogRecord) -> None:
        if not enabled or record.name.startswith(IGNORED):
            return
        try:
            message = record.getMessage()
            if message.startswith("Exception in ASGI application"):
                return  # already recorded, without the values, as "Unhandled error"
            _pending.put_nowait({
                "level": record.levelname,
                "source": record.name[:100],
                "message": message.replace("\x00", "")[:2000],  # Postgres refuses NUL
                "detail": _safe_traceback(record.exc_info)[-4000:] if record.exc_info else None,
                "timestamp": datetime.utcfromtimestamp(record.created),
            })
        except Exception:
            self.handleError(record)  # logging must never break the request


def _write_forever() -> None:
    while True:
        batch = [_pending.get()]
        while len(batch) < 200 and not _pending.empty():
            batch.append(_pending.get_nowait())
        try:
            with SessionLocal() as db:
                db.add_all([SystemLog(**entry) for entry in batch])
                db.flush()
                newest = db.query(func.max(SystemLog.id)).scalar()
                db.query(SystemLog).filter(SystemLog.id <= newest - MAX_ENTRIES).delete()
                db.commit()
        except Exception:
            traceback.print_exc()  # logging it here would loop
        finally:
            for _ in batch:
                _pending.task_done()


def flush() -> None:
    """Wait until everything logged so far is stored."""
    if _writer and _writer.is_alive():
        _pending.join()


def record_request(method: str, path: str, status: int, milliseconds: float) -> None:
    # Not logged: CORS preflights, and the host's health checks, which would fill
    # the log and stop the database from ever going idle.
    if method == "OPTIONS" or (path == "/health" and status < 400):
        return
    level = logging.ERROR if status >= 500 else logging.WARNING if status >= 400 else logging.INFO
    requests.log(level, "%s %s → %s (%.0f ms)", method, path, status, milliseconds)


def install() -> None:
    global _writer
    root = logging.getLogger()
    if any(isinstance(h, DatabaseLogHandler) for h in root.handlers):
        return
    if not root.handlers:
        # Any handler on the root logger switches off Python's console fallback.
        console = logging.StreamHandler()
        console.setLevel(logging.WARNING)
        root.addHandler(console)
    handler = DatabaseLogHandler(level=logging.INFO)
    root.addHandler(handler)
    root.setLevel(logging.INFO)
    server = logging.getLogger("uvicorn")
    if not server.propagate:  # uvicorn's own messages don't reach the root logger
        server.addHandler(handler)
    _writer = threading.Thread(target=_write_forever, name="system-log", daemon=True)
    _writer.start()
