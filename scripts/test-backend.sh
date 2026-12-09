#!/usr/bin/env bash
# Runs the Django tests on the project PostgreSQL. Extra arguments go to `manage.py test`,
# e.g. `--tag=isolation` or `apps.reservations`.
set -euo pipefail
cd "$(dirname "$0")/.."
bash scripts/dev-db.sh >/dev/null
PY="${PYTHON:-.venv/bin/python}"
export SMARTSTOCK_ENV_ID=local
export SMARTSTOCK_SECRET_KEY="${SMARTSTOCK_SECRET_KEY:-test-only-secret-key-not-for-production}"
export SMARTSTOCK_ADMIN_SITE_URL="${SMARTSTOCK_ADMIN_SITE_URL:-admin/}"
export SMARTSTOCK_DB_NAME=smartstock SMARTSTOCK_DB_USER=smartstock SMARTSTOCK_DB_PASSWORD=
export SMARTSTOCK_DB_HOST=localhost SMARTSTOCK_DB_PORT="${SMARTSTOCK_DEV_DB_PORT:-54329}"
"$PY" manage.py test --noinput --parallel "${SMARTSTOCK_TEST_PARALLEL:-4}" "$@"
