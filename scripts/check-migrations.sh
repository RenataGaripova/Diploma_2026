#!/usr/bin/env bash
# Migrations are in sync with the models and apply to an empty PostgreSQL database.
set -euo pipefail
cd "$(dirname "$0")/.."
bash scripts/dev-db.sh >/dev/null
PORT="${SMARTSTOCK_DEV_DB_PORT:-54329}"
PY="${PYTHON:-.venv/bin/python}"
export SMARTSTOCK_ENV_ID=local SMARTSTOCK_SECRET_KEY=migration-check SMARTSTOCK_ADMIN_SITE_URL=admin/
export SMARTSTOCK_DB_NAME=smartstock_migcheck SMARTSTOCK_DB_USER=smartstock SMARTSTOCK_DB_PASSWORD=
export SMARTSTOCK_DB_HOST=localhost SMARTSTOCK_DB_PORT="$PORT"
psql -h localhost -p "$PORT" -U smartstock -d postgres -qc "DROP DATABASE IF EXISTS smartstock_migcheck;"
psql -h localhost -p "$PORT" -U smartstock -d postgres -qc "CREATE DATABASE smartstock_migcheck;"
"$PY" manage.py makemigrations --check --dry-run
"$PY" manage.py migrate --noinput >/dev/null
"$PY" manage.py migrate --check
psql -h localhost -p "$PORT" -U smartstock -d postgres -qc "DROP DATABASE smartstock_migcheck;"
echo "migrations OK"
