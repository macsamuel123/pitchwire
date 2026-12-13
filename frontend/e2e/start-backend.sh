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
export CONSULTANCY_CONFIG=../config.demo
export SCHEDULER_ENABLED=false
export SEARCH_ON_STARTUP=false
export ALLOWED_ORIGINS="${FRONTEND_ORIGIN:-http://localhost:3200}"

PYTHON="${PYTHON:-python}"
"$PYTHON" -m alembic -c alembic/alembic.ini upgrade head
exec "$PYTHON" -m uvicorn main:app --port "${BACKEND_PORT:-8100}"
