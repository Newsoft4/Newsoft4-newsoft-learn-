#!/usr/bin/env bash
set -eu
if [ "${APP_ENV:-development}" = "production" ]; then
  exec bash start.sh "$@"
fi
python -m pip install -r requirements.txt
python manage.py migrate --noinput
python manage.py collectstatic --noinput
exec python manage.py runserver "0.0.0.0:${PORT:-8000}" --noreload
