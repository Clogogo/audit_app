# FinanceAudit

A finance and payroll audit application: transaction tracking, bank statement reconciliation, AI summaries and AI-assisted bank-statement parsing, staff payroll (with loans and one-off salary advances), tax reporting, and audit logging.

- **Backend:** FastAPI (Python 3.13) + SQLAlchemy 2.0 — `apps/api/`
- **Frontend:** React 18 + Vite + TypeScript + Tailwind CSS — `apps/web/`
- **Tasks:** npm scripts in the root `package.json`

## Production

| Component | Host | Notes |
|---|---|---|
| Frontend | [Vercel](https://vercel.com) | Deploys from `main` on every push |
| Backend  | [Render](https://render.com) | Web service `financeaudit-api`, deploys from `main` via a deploy hook |
| Database | [Neon](https://neon.tech) (managed Postgres) | `DATABASE_URL` set in Render's environment, not committed |
| Email    | [Maileroo](https://maileroo.com) | Transactional email — password reset, welcome, password-changed notices |

Both deploys are triggered by the `deploy-frontend` / `deploy-backend` jobs in [`.github/workflows/deploy.yml`](.github/workflows/deploy.yml), gated to run only `on: push` to `main`. Render's own auto-deploy is disabled (`autoDeploy: "no"` on the service) — the GitHub Actions deploy hook is the only thing that triggers a backend deploy.

The backend deploy job polls the Render API until the new deploy reports `live` (or fails fast on `build_failed`/`deactivated`/`canceled`), so a red `Deploy → Render` check means the deploy did not succeed, not just that the API call timed out.

## Branching & release flow

```
feature/* ──PR──▶ staging ──test──▶ PR ──▶ main ──auto-deploy──▶ production
```

- **`staging`** — every change lands here first. A push deploys the web app to
  https://audit-app-git-staging-mls-b5ba.vercel.app (Vercel preview, sign-in required) and the API to
  the Render service `audit_app_staging`, which uses the Neon `staging` database branch: a copy of
  production, so treat its data as real. Promote by opening a pull request from `staging` to `main`.

- **`main`** — production. Changes go in through a pull request, which needs:
  - the four CI checks: `Backend — checks`, `Backend — tests (Postgres)`, `Frontend — build`, `Frontend — tests`
  - the branch to be up to date with `main`
  - a successful `Preview – audit-app` deployment from Vercel
  - every review comment thread marked resolved

After merging, delete the feature branch (`gh pr merge --delete-branch`), then `git checkout main && git pull`.

## Local development

### Prerequisites
- Node.js 22, npm
- Python 3.13 (a venv at `apps/api/.venv` is expected — Homebrew Python on macOS is externally managed and won't allow global `pip install`)
- [Tesseract OCR](https://github.com/tesseract-ocr/tesseract) (`brew install tesseract` on macOS) — used for OCR of scanned PDF bank statements

### Setup

```bash
# Install JS dependencies (root + frontend)
npm install

# Python dependencies
cd apps/api
python3.13 -m venv .venv
.venv/bin/pip install -r requirements.txt -r requirements-dev.txt
cp .env.example .env   # then fill in the values below
cd ../..
```

### Environment variables

Backend (`apps/api/.env`, see [`.env.example`](apps/api/.env.example)):

| Variable | Required | Notes |
|---|---|---|
| `SECRET_KEY` | Yes | App refuses to start without it — no insecure default |
| `ALGORITHM` | No | Defaults to `HS256` |
| `ACCESS_TOKEN_EXPIRE_MINUTES` | No | Defaults to `1440` (24h) |
| `OPENROUTER_API_KEY` | For AI features | Routes AI requests through [OpenRouter](https://openrouter.ai) |
| `OPENROUTER_MODEL` | No | Defaults to `openrouter/free`, OpenRouter's free model router |
| `DATABASE_URL` | No locally | SQLite (`finance.db` at repo root) if unset; Postgres in production |
| `FRONTEND_URL` | Production only | Used for CORS and to build links in password-reset/welcome emails |
| `MAILEROO_API_KEY` / `MAILEROO_FROM_EMAIL` | For password reset emails | Must both be set together — `/auth/forgot-password` short-circuits without creating a token if either is missing |
| `UPLOAD_DIR` | No | Defaults to `uploads/` locally; `/tmp/uploads` in production (Render free tier has no persistent disk) |
| `MAX_UPLOAD_SIZE_MB` | No | Defaults to `50` |
| `SQL_ECHO` | No | Set `True` to log SQL queries |

### Database and school setup

The API initializes the database at startup. SQLAlchemy creates missing tables, then `initialize_database()` adds columns/indexes needed by older installations and seeds the base school, permissions, and default role templates. Locally it uses `finance.db` in the repository root unless `DB_PATH` points elsewhere. In production, `DATABASE_URL` points to the shared Neon Postgres database; each API instance uses that same database.

Registration normalizes the submitted school name and either finds the existing active school or creates a new `schools` row. A new school gets a generated database ID, copies the default role templates, and links the first registrant to it through `school_memberships` as the active school administrator. A registration for an existing school creates a pending membership for that user's email. Tenant records carry `school_id` so each school reads and writes its own data.

### Application owner access

School administrators and the application owner are separate roles. System Log is reserved for the application owner and is checked by the API, not just hidden in navigation. To grant owner access, first create an account and ensure it has an active school membership, then run this operator command against the intended database:

```bash
cd apps/api
.venv/bin/python manage_platform_admin.py owner@example.com
```

The command sets `users.is_platform_admin`; it requires database access and is not exposed as an HTTP endpoint. Set `DATABASE_URL` to the production database when promoting the production owner. To revoke access, add `--revoke`.


> Note: `render.yaml` and `.env.example` also reference `CORS_ORIGINS`, but the current code only reads `FRONTEND_URL` for CORS — `CORS_ORIGINS` is unused.

Frontend (`apps/web/.env` or root `.env` consumed by Vite): `VITE_API_URL` — the backend base URL. Falls back to `http://localhost:8000` if unset.

### Run

```bash
npm start                       # both frontend (:4200) and backend (:8000) in parallel
npm run start:web               # frontend only
npm run start:api               # backend only — uvicorn --reload
```

- Frontend: http://localhost:4200
- Backend + interactive API docs: http://localhost:8000/docs

### Tests

```bash
# Backend
cd apps/api && source .venv/bin/activate && pytest tests -q

# Frontend
npm test                        # vitest
npx tsc --noEmit -p apps/web/tsconfig.app.json   # typecheck
npm run build                   # production build
```

CI runs the backend suite against a real Postgres service container (not SQLite) — SQLite has previously hidden production-only bugs around boolean-column comparisons and date functions.

## Key features

- Transaction CRUD with full audit logging
- Bank statement import (CSV/Excel/PDF) with a reconciliation engine
- AI features (OpenRouter free model router): dashboard and staff summaries, AI bank-statement parsing (separate API; statement import itself uses keyword rules only)
- Staff Loans — installment-based, recovery driven by recorded `StaffLoanPayment` entries (not a formula)
- Advance Payment (IOU) — one-off salary advances, fully recovered from the next payroll run processed after they're issued
- Payroll — computes net pay per staff member per period, factoring in loan and advance deductions (capped together so they can never exceed a line's earnings) and other deductions
- Tax / financial statements, asset register, audit log, CSV/PDF report export
- Dark mode (class-based Tailwind theming, persisted, no flash-of-wrong-theme on load)

## Project structure

```
apps/
  api/                  FastAPI backend
    routers/            One file per resource (transactions, payroll, advance_payments, ...)
    models.py           SQLAlchemy models
    schemas.py           Pydantic schemas
    tests/               pytest suite
  web/
    src/
      pages/             Route-level components
      components/        Shared UI components
      api/                Typed API client (client.ts, types.ts)
      contexts/           React context providers (auth, etc.)
.github/workflows/      CI + deploy pipeline
render.yaml             Render service definition (backend)
vercel.json             Vercel build config (frontend)
```

## Security notes

- Every router except the public auth endpoints (`/auth/login`, `/auth/register`, `/auth/forgot-password`, `/auth/reset-password`) requires a logged-in user via JWT.
- Passwords are hashed with bcrypt; password reset uses single-use, expiring, emailed tokens (not a recovery code).
- Security headers (`X-Content-Type-Options`, `X-Frame-Options`, HSTS, `Referrer-Policy`) are applied to every response.
- Registration is currently open (no invite code) — anyone can self-register an account.
