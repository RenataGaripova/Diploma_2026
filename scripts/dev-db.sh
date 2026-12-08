#!/usr/bin/env bash
# Starts a project-only PostgreSQL (data in .pgdata/, port 54329, no password).
# Used for local development and for the tests (locking needs PostgreSQL).
set -euo pipefail
cd "$(dirname "$0")/.."
export LC_ALL="${LC_ALL:-en_US.UTF-8}" LANG="${LANG:-en_US.UTF-8}"
PORT="${SMARTSTOCK_DEV_DB_PORT:-54329}"
if [ ! -d .pgdata ]; then
  initdb -D .pgdata -U smartstock --auth=trust -E UTF8 --locale=en_US.UTF-8 >/dev/null
fi
if ! pg_ctl -D .pgdata status >/dev/null 2>&1; then
  pg_ctl -D .pgdata -o "-p $PORT -k /tmp -c listen_addresses=localhost" -l .pgdata/server.log -w start >/dev/null
fi
psql -h localhost -p "$PORT" -U smartstock -d postgres -Atc \
  "SELECT 1 FROM pg_database WHERE datname='smartstock'" | grep -q 1 \
  || psql -h localhost -p "$PORT" -U smartstock -d postgres -qc "CREATE DATABASE smartstock;"
echo "PostgreSQL is running on localhost:$PORT (database smartstock, user smartstock)"
