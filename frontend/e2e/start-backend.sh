#!/bin/sh
# Backend for the `live` Playwright project: a fresh SQLite database, migrated, with fake
# providers, so nothing costs money or leaves the machine.
set -e
HERE="$(cd "$(dirname "$0")" && pwd)"
TMP="$HERE/.tmp"
mkdir -p "$TMP"
rm -f "$TMP/live.db"

cd "$HERE/../../backend"
export DATABASE_URL="sqlite:///$TMP/live.db"
export FAKE_PROVIDERS=true
export ENVIRONMENT=dev
export CONSULTANCY_CONFIG=config.demo  # relative paths resolve against the repo root
export SCHEDULER_ENABLED=false
export SEARCH_ON_STARTUP=false
# The fake Hunter answers lookups and email verification (M20); no real key is ever used.
export HUNTER_API_KEY=fake
# API_TOKEN comes from playwright.config.ts; the browser never talks to this server directly.
: "${API_TOKEN:?API_TOKEN must be set for the live e2e backend}"
export API_TOKEN

PYTHON="${PYTHON:-python}"
"$PYTHON" -m alembic -c alembic/alembic.ini upgrade head
exec "$PYTHON" -m uvicorn main:app --port "${BACKEND_PORT:-8100}"
