from dotenv import load_dotenv
load_dotenv()  # loads apps/api/.env → sets OPENROUTER_API_KEY in os.environ

import logging
import os
import time
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from slowapi import _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded

from sqlalchemy import text
from database import engine, Base, initialize_database
import models  # noqa: ensure all models are registered before create_all
from utils.rate_limit import limiter
from utils import system_log

from routers import transactions, bank_statements, bank_accounts, reconciliation, reports, audit_log, llm_bank_statements, duplicates, auth
from routers import system_log as system_log_router
from routers import library
from routers import financial_reports, accounting, tax, financial_statements, assets, staff_loans, staff_directory, payroll, payroll_reconciliation, payroll_schedule, terms, school_loans, advance_payments, users, roles, inventory, school_profile, teacher_bonuses, students, student_statements, classes, payment_types, charges, families, settings, schools, school_requests, payment_checklist, slack

system_log.install()
logger = logging.getLogger(__name__)

if __name__ != "__pytest_main__":
    # Ensure local SQLite DB is initialized when running the app normally.
    try:
        initialize_database()
    except Exception:
        # Keep startup resilient; initialization can also be run via init_db.py
        logger.exception("Database initialization failed")

@asynccontextmanager
async def lifespan(_: FastAPI):
    logger.info("API started")
    yield
    system_log.flush()


def docs_settings(env) -> dict:
    """The API docs list every endpoint, so the deployed API (Render sets
    RENDER) doesn't serve them."""
    return {"docs_url": None, "redoc_url": None, "openapi_url": None} if env.get("RENDER") else {}


app = FastAPI(
    **docs_settings(os.environ),
    lifespan=lifespan,
    title="FinanceAudit API",
    description="School finance management with AI statement parsing and bank statement reconciliation",
    version="1.0.0",
)

app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)


@app.middleware("http")
async def record_requests(request: Request, call_next):
    started = time.perf_counter()

    def record(status: int) -> None:
        # Path only: query strings can carry tokens.
        system_log.record_request(request.method, request.url.path, status, (time.perf_counter() - started) * 1000)

    try:
        response = await call_next(request)
    except Exception:
        logger.exception("Unhandled error on %s %s", request.method, request.url.path)
        record(500)
        raise
    record(response.status_code)
    return response


@app.middleware("http")
async def add_security_headers(request: Request, call_next):
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Strict-Transport-Security"] = "max-age=63072000; includeSubDomains"
    response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    return response


import os as _os

_origins = ["http://localhost:4200", "http://localhost:3000"]
# FRONTEND_URL is set in Render env vars to your stable Vercel production URL.
_frontend_url = _os.getenv("FRONTEND_URL", "")
if _frontend_url:
    _origins.append(_frontend_url.rstrip("/"))

app.add_middleware(
    CORSMiddleware,
    allow_origins=_origins,
    # Vercel generates a new random preview URL on every deploy
    # (e.g. audit-aaduzxlng-clogogos-projects.vercel.app) and a separate
    # stable per-branch alias (e.g. audit-app-git-staging-clogogos-projects.vercel.app)
    # — match either shape so CORS doesn't break on new deploys or branches.
    allow_origin_regex=r"^https://audit(-app-git-[a-z0-9-]+|-[a-z0-9]+)?-clogogos-projects\.vercel\.app$",
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth.router)
app.include_router(schools.router)
app.include_router(school_requests.router)
app.include_router(payment_checklist.router)
app.include_router(slack.router)
app.include_router(transactions.router)
app.include_router(bank_statements.router)
app.include_router(llm_bank_statements.router)
app.include_router(bank_accounts.router)
app.include_router(reconciliation.router)
app.include_router(duplicates.router)
app.include_router(reports.router)
app.include_router(audit_log.router)
app.include_router(system_log_router.router)
app.include_router(library.router)
app.include_router(tax.router)
app.include_router(financial_statements.router)
app.include_router(assets.router)
app.include_router(staff_loans.router)
app.include_router(staff_directory.router)
app.include_router(accounting.router)
app.include_router(financial_reports.router)
app.include_router(payroll.router)
app.include_router(payroll_reconciliation.router)
app.include_router(payroll_schedule.router)
app.include_router(terms.router)
app.include_router(school_loans.router)
app.include_router(advance_payments.router)
app.include_router(users.router)
app.include_router(roles.router)
app.include_router(inventory.router)
app.include_router(school_profile.router)
app.include_router(settings.router)
app.include_router(teacher_bonuses.router)
app.include_router(students.router)
app.include_router(student_statements.router)
app.include_router(classes.router)
app.include_router(payment_types.router)
app.include_router(charges.router)
app.include_router(families.router)


@app.get("/health")
def health():
    import ai_worker
    import os
    
    ai_status = ai_worker.get_provider_status()
    
    # Check if OCR is available
    ocr_available = False
    try:
        import pytesseract
        import pdf2image
        pytesseract.get_tesseract_version()
        ocr_available = True
    except:
        pass
    
    return {
        "status": "ok",
        "ai": ai_status,
        "ocr": {
            "available": ocr_available,
            "note": "Install tesseract for scanned PDF support: brew install tesseract" if not ocr_available else "OCR ready"
        },
        "supported_formats": {
            "statements": ["CSV", "Excel (.xlsx/.xls)", "PDF"],
            "max_file_size": "50MB"
        }
    }
