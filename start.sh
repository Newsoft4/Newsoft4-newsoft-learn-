#!/usr/bin/env bash
set -eu
export APP_ENV=production
# "bash start.sh demo" publishes the fictional demonstration: private sample
# classes, no passwords, no administration and no real records.
if [ "${1:-}" = "demo" ] || [ "${DEMO_MODE:-0}" = "1" ]; then
  export DEMO_MODE=1
  if [ -z "${DJANGO_SECRET_KEY:-}" ]; then
    DJANGO_SECRET_KEY="$(python -c 'import secrets; print(secrets.token_urlsafe(64))')"
    export DJANGO_SECRET_KEY
  fi
fi
python manage.py collectstatic --noinput
python manage.py migrate --noinput
if [ "${DEMO_MODE:-0}" != "1" ]; then
  if [ -n "${INITIAL_ADMIN:-}" ]; then
    python manage.py initialadmin
  elif [ -z "${SITE_HOST:-}" ]; then
    # Prints a single-use link for the first administrator, once.
    python manage.py invite --role admin --first-admin
  fi
fi
unset INITIAL_ADMIN INITIAL_PASSWORD
exec python -m gunicorn portal.wsgi:application --bind "${BIND:-0.0.0.0}:${PORT:-8000}" --no-control-socket --workers 2 --threads 4 --timeout 120 --access-logfile - --access-logformat '%(m)s %(U)s %(s)s %(L)s'
