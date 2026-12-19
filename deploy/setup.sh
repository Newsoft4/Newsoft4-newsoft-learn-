#!/usr/bin/env bash
# Prepare Newsoft Learn on a private server. Run from the project folder with
# the Python environment active: bash deploy/setup.sh
set -eu
cd "$(dirname "$0")/.."
if [ ! -f .env ]; then
  cp deploy/env.example .env
  key="$(python -c 'import secrets; print(secrets.token_urlsafe(64))')"
  sed -i "s|^DJANGO_SECRET_KEY=.*|DJANGO_SECRET_KEY=${key}|" .env
  chmod 600 .env
  echo "Created .env with a new secret key."
fi
python -m pip install -r requirements.txt
python manage.py collectstatic --noinput
python manage.py migrate --noinput
if ! grep -q '^DEMO_MODE=1' .env; then
  python manage.py initialadmin
fi
python manage.py check --deploy
mkdir -p tmp && touch tmp/restart.txt
echo "Ready. Serve it at https://www.learn.newsoftplc.net and open /health/."
