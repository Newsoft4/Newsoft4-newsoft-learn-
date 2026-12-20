#!/usr/bin/env bash
# Bring the running Learn App up to the latest code on GitHub (branch main).
# Run as root on the server:  bash /srv/newsoft-learn/deploy/update.sh
# The GitHub "Publish" workflow runs exactly this over SSH after the tests pass.
#
# It backs up the database, fetches the code, installs packages, applies
# database changes, restarts the service and checks that it answers. If the
# service does not answer afterwards, it returns to the previous code.
set -euo pipefail

DIR="${LEARN_DIR:-/srv/newsoft-learn}"
RUNAS="${LEARN_USER:-learn}"
SERVICE="${LEARN_SERVICE:-newsoft-learn}"
BRANCH="${LEARN_BRANCH:-main}"

say() { printf '\n== %s\n' "$*"; }
as() {
  if [ "$(id -un)" = "$RUNAS" ]; then bash -c "cd '$DIR' && $1"
  else runuser -u "$RUNAS" -- bash -c "cd '$DIR' && $1"; fi
}
port() { sed -n 's/.*--bind 127\.0\.0\.1:\([0-9]*\).*/\1/p' "/etc/systemd/system/$SERVICE.service" 2>/dev/null | head -1; }
healthy() {
  local p; p="$(port)"; p="${p:-8017}"
  local host; host="$(sed -n 's/^SITE_HOST=//p' "$DIR/.env" | head -1)"
  for _ in 1 2 3 4 5 6 7 8 9 10; do
    code="$(curl -s -o /dev/null -w '%{http_code}' -H "Host: ${host:-www.learn.newsoftplc.net}" -H 'X-Forwarded-Proto: https' "http://127.0.0.1:$p/health/" || true)"
    [ "$code" = "200" ] && return 0
    sleep 2
  done
  return 1
}

[ -d "$DIR/.git" ] || { echo "STOPPED: $DIR is not installed. Run deploy/install-bluehost.sh first." >&2; exit 1; }

before="$(as 'git rev-parse HEAD')"
say "Backing up the database"
as 'source .venv/bin/activate && python manage.py backup' || echo "WARNING: backup did not run."

say "Fetching the latest code"
as "git fetch --quiet origin '$BRANCH' && git merge --ff-only 'origin/$BRANCH'"
after="$(as 'git rev-parse HEAD')"
if [ "$before" = "$after" ] && [ -z "${LEARN_FORCE:-}" ]; then
  echo "Already up to date at ${after:0:10}. Nothing to do."
  exit 0
fi

say "Installing packages and applying database changes"
as 'source .venv/bin/activate && python -m pip install -q -r requirements.txt && python manage.py collectstatic --noinput >/dev/null && python manage.py migrate --noinput && python manage.py check --deploy >/dev/null 2>&1'

# Servers installed before release 2.4 gain the daily renewal notice.
CRON_FILE="/etc/cron.d/newsoft-learn"
if [ -f "$CRON_FILE" ] && [ -w "$CRON_FILE" ] && ! grep -q "manage.py renewals" "$CRON_FILE"; then
  printf '%s\n' "# Daily notice to the administrator of subscriptions ending within 90 days." \
    "25 2 * * * $RUNAS cd $DIR && .venv/bin/python manage.py renewals >/dev/null 2>&1" >> "$CRON_FILE"
  echo "Added the daily renewal notice to $CRON_FILE."
fi

say "Restarting the service"
if [ -z "${LEARN_NO_SERVICE:-}" ]; then
  systemctl restart "$SERVICE"
  if healthy; then
    echo "Learn App is running at ${after:0:10} (was ${before:0:10})."
  else
    echo "The service did not answer after the update. Returning to ${before:0:10}." >&2
    as "git reset --hard '$before' && source .venv/bin/activate && python -m pip install -q -r requirements.txt && python manage.py collectstatic --noinput >/dev/null"
    systemctl restart "$SERVICE"
    echo "STOPPED: the previous code is running again. Database changes, if any, were kept; the nightly and pre-update backups are in $DIR/data/backups. Read: journalctl -u $SERVICE -n 80" >&2
    exit 1
  fi
else
  echo "Updated to ${after:0:10} (service restart skipped)."
fi
