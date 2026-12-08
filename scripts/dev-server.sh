#!/usr/bin/env bash
# Django API on :8000 against the project PostgreSQL (scripts/dev-db.sh).
# The Angular dev server (cd frontend && npm start) proxies /api here, so the
# app and the API share one origin, as online.
set -euo pipefail
cd "$(dirname "$0")/.."
bash scripts/dev-db.sh >/dev/null
export SMARTSTOCK_DB_NAME=smartstock SMARTSTOCK_DB_USER=smartstock SMARTSTOCK_DB_PASSWORD=
export SMARTSTOCK_DB_HOST=localhost SMARTSTOCK_DB_PORT="${SMARTSTOCK_DEV_DB_PORT:-54329}"
PY="${PYTHON:-.venv/bin/python}"
"$PY" manage.py migrate --noinput >/dev/null
exec "$PY" manage.py runserver 8000
