"""Records server activity, warnings and errors in the database, for the System Log page."""
import logging
import traceback

from database import SessionLocal
from models import SystemLog

MAX_ENTRIES = 1000
# sqlalchemy: writing an entry would log again. passlib.handlers.bcrypt: a harmless
# version warning on every start.
IGNORED = ("sqlalchemy", "passlib.handlers.bcrypt")


def _safe_traceback(exc_info) -> str:
    """Where it failed and the exception type. The exception's own message is
    left out: database errors quote the values they were given."""
    exc_type, _, tb = exc_info
    return "".join(traceback.format_tb(tb)) + exc_type.__name__


class DatabaseLogHandler(logging.Handler):
    def emit(self, record: logging.LogRecord) -> None:
        if record.name.startswith(IGNORED):
            return
        try:
            with SessionLocal() as db:
                entry = SystemLog(
                    level=record.levelname,
                    source=record.name[:100],
                    message=record.getMessage()[:2000],
                    detail=_safe_traceback(record.exc_info)[-4000:] if record.exc_info else None,
                )
                db.add(entry)
                db.flush()
                oldest_kept = (
                    db.query(SystemLog.id).order_by(SystemLog.id.desc()).offset(MAX_ENTRIES - 1).limit(1).scalar()
                )
                if oldest_kept:
                    db.query(SystemLog).filter(SystemLog.id < oldest_kept).delete()
                db.commit()
        except Exception:
            self.handleError(record)  # logging must never break the request


# What the server did (requests, starts), as opposed to what went wrong inside it.
activity = logging.getLogger("system")


def record_request(method: str, path: str, status: int, milliseconds: float) -> None:
    """Changes and failures only — successful reads would push everything else out."""
    # Redirects (/terms → /terms/) are followed by the real request, which is recorded.
    if method == "OPTIONS" or 300 <= status < 400 or (method in ("GET", "HEAD") and status < 400):
        return
    level = logging.ERROR if status >= 500 else logging.WARNING if status >= 400 else logging.INFO
    activity.log(level, "%s %s → %s (%.0f ms)", method, path, status, milliseconds)


def install() -> None:
    root = logging.getLogger()
    if any(isinstance(h, DatabaseLogHandler) for h in root.handlers):
        return
    if not root.handlers:
        # Any handler on the root logger switches off Python's console fallback.
        console = logging.StreamHandler()
        console.setLevel(logging.WARNING)
        root.addHandler(console)
    root.addHandler(DatabaseLogHandler(level=logging.WARNING))
    activity.setLevel(logging.INFO)
    activity.propagate = False  # or the root handler would record it a second time
    activity.addHandler(DatabaseLogHandler(level=logging.INFO))
