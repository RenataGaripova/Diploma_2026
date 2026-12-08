#!/bin/sh
# Start of the hosted app: migrations, owner from env, optional demo data,
# then gunicorn. Everything here is idempotent.
set -e
python manage.py migrate --noinput
python manage.py ensure_owner
if [ "${SMARTSTOCK_DEMO_SEED:-0}" = "1" ]; then
  python manage.py seed_demo --if-empty
fi
exec gunicorn settings.wsgi:application \
  --bind "0.0.0.0:${PORT:-8000}" \
  --workers "${WEB_CONCURRENCY:-2}" \
  --timeout 60 \
  --access-logfile -
