#!/usr/bin/env bash
# Which API the built site talks to. A preview (including the `staging` branch) must never
# reach production, whatever environment variables the Vercel project has.
set -euo pipefail

if [ "${VERCEL_ENV:-}" = "preview" ]; then
  VITE_API_URL="https://audit-app-1-7pz3.onrender.com"   # Render: audit_app_staging
else
  VITE_API_URL="${VITE_API_URL:-https://audit-app-yw5z.onrender.com}"   # Render: audit_app_prod
fi
export VITE_API_URL

cd apps/web && npx vite build
