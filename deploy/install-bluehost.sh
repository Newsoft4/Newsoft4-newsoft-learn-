#!/usr/bin/env bash
# Install or update Learn App on a Bluehost VPS or dedicated server
# (cPanel and WHM, root access), served only at https://www.learn.newsoftplc.net.
#
# Before running: in cPanel create the subdomain learn.newsoftplc.net.
# Then sign in over SSH as root and run:
#
#   curl -fsSL https://raw.githubusercontent.com/Newsoft4/Newsoft4-newsoft-learn-/main/deploy/install-bluehost.sh | bash
#
# Safe to run again: it updates the code and restarts the service.
#
# What it changes on the server, and nothing else:
#   /srv/newsoft-learn                      the application, owned by a new "learn" user
#   newsoft-learn.service                   the application on 127.0.0.1:8017
#   two Apache include files                for the learn.newsoftplc.net site only
#   /etc/cron.d/newsoft-learn               a nightly database backup
# Uploaded recordings and student work are kept in /srv/newsoft-learn/data/media.
# Other sites on the server are not touched. If the Apache check fails, the two
# include files are removed again before the script stops.
set -euo pipefail

HOST="www.learn.newsoftplc.net"
SUB="learn.newsoftplc.net"
ALIAS="learn.newsoftplc.net"
REPO="https://github.com/Newsoft4/Newsoft4-newsoft-learn-"
DIR="/srv/newsoft-learn"
PORT="${LEARN_PORT:-8017}"
CP="/usr/local/cpanel"

say() { printf '\n== %s\n' "$*"; }
stop() { printf '\nSTOPPED: %s\n' "$*" >&2; exit 1; }

[ "$(id -u)" = "0" ] || stop "Root access is needed. This works on a Bluehost VPS or dedicated server. Shared hosting cannot run this application."
[ -d "$CP" ] || stop "cPanel was not found. On a server without cPanel use deploy/install.sh."

OWNER="$("$CP/scripts/whoowns" "$SUB" 2>/dev/null || true)"
[ -n "$OWNER" ] || stop "No cPanel account owns $SUB. Create that subdomain in cPanel (Domains), then run this again."
[ -f "/var/cpanel/userdata/$OWNER/$SUB" ] || stop "cPanel has no site record for $SUB under the account $OWNER."
echo "cPanel account: $OWNER"

say "Installing system packages"
if command -v dnf >/dev/null; then
  dnf install -y git curl
  dnf install -y python3.12 || dnf install -y python3.11 || true
elif command -v apt-get >/dev/null; then
  export DEBIAN_FRONTEND=noninteractive
  apt-get update -y
  apt-get install -y git curl python3 python3-venv
elif command -v yum >/dev/null; then
  yum install -y git curl
fi
PY=""
for v in python3.13 python3.12 python3.11 python3.10 python3; do
  if command -v "$v" >/dev/null && "$v" -c 'import sys; sys.exit(sys.version_info < (3, 10))'; then
    PY="$v"
    break
  fi
done
[ -n "$PY" ] || stop "Python 3.10 or newer is not available on this operating system. AlmaLinux 8 or newer, or Ubuntu 22.04 or newer, is needed."

HTTPD="$(command -v httpd || command -v apache2 || true)"
[ -n "$HTTPD" ] || stop "Apache was not found."
modules="$("$HTTPD" -M 2>/dev/null || true)"
if ! printf '%s' "$modules" | grep -q "proxy_http_module"; then
  (dnf install -y ea-apache24-mod_proxy_http || apt-get install -y ea-apache24-mod-proxy-http) \
    || stop "Apache needs the proxy_http module. Add it in WHM, EasyApache 4, then run this again."
fi
if ! printf '%s' "$modules" | grep -q "headers_module"; then
  (dnf install -y ea-apache24-mod_headers || apt-get install -y ea-apache24-mod-headers) \
    || stop "Apache needs the headers module. Add it in WHM, EasyApache 4, then run this again."
fi

if command -v ss >/dev/null && ss -ltn 2>/dev/null | grep -qE "[:.]$PORT "; then
  systemctl is-active --quiet newsoft-learn || stop "Port $PORT is in use. Run again with LEARN_PORT set to a free port."
fi

say "Fetching the application"
id learn >/dev/null 2>&1 || useradd --system --no-create-home --home-dir "$DIR" --shell /sbin/nologin learn
mkdir -p "$DIR"
chown learn: "$DIR"
if [ -d "$DIR/.git" ]; then
  runuser -u learn -- git -C "$DIR" pull --ff-only
else
  runuser -u learn -- git clone "$REPO" "$DIR"
fi
chmod 750 "$DIR"

say "Preparing Python and the database"
if [ ! -f "$DIR/.env" ]; then
  runuser -u learn -- bash -c "cd '$DIR' && cp deploy/env.example .env && chmod 600 .env"
  # Accounts are kept in one database file on this server's disk.
  sed -i 's|^DATABASE_URL=.*|DATABASE_URL=sqlite:///data/learn.sqlite3|' "$DIR/.env"
fi
[ -d "$DIR/.venv" ] || runuser -u learn -- "$PY" -m venv "$DIR/.venv"
runuser -u learn -- bash -c "cd '$DIR' && source .venv/bin/activate && SKIP_FIRST_ADMIN=1 bash deploy/setup.sh"

say "Starting the service"
cat > /etc/systemd/system/newsoft-learn.service <<UNIT
[Unit]
Description=Learn App
After=network.target

[Service]
User=learn
WorkingDirectory=$DIR
Environment=BIND=127.0.0.1
Environment=PORT=$PORT
ExecStart=/usr/bin/env bash -c 'source .venv/bin/activate && set -a && . ./.env && set +a && exec bash start.sh'
Restart=on-failure
NoNewPrivileges=true
PrivateTmp=true

[Install]
WantedBy=multi-user.target
UNIT
systemctl daemon-reload
systemctl enable newsoft-learn >/dev/null
systemctl restart newsoft-learn
ok=0
for _ in $(seq 1 25); do
  if curl -fsS -H "Host: $HOST" -H "X-Forwarded-Proto: https" "http://127.0.0.1:$PORT/health/" >/dev/null 2>&1; then
    ok=1
    break
  fi
  sleep 1
done
[ "$ok" = "1" ] || stop "The application did not start. Read: journalctl -u newsoft-learn -n 50"

cat > /etc/cron.d/newsoft-learn <<CRON
# Nightly copy of the Learn App database, newest 14 kept.
15 2 * * * learn cd $DIR && .venv/bin/python manage.py backup >/dev/null 2>&1
# Daily notice to the administrator of subscriptions ending within 90 days.
25 2 * * * learn cd $DIR && .venv/bin/python manage.py renewals >/dev/null 2>&1
CRON
chmod 644 /etc/cron.d/newsoft-learn

say "Connecting Apache for $SUB only"
files=()
for kind in std ssl; do
  folder="/etc/apache2/conf.d/userdata/$kind/2_4/$OWNER/$SUB"
  mkdir -p "$folder"
  scheme="http"
  [ "$kind" = "ssl" ] && scheme="https"
  cat > "$folder/newsoft-learn.conf" <<CONF
# Learn App: pass this site to the application on 127.0.0.1:$PORT.
# Written by deploy/install-bluehost.sh. Delete this file and run
# $CP/scripts/rebuildhttpdconf to undo.
<IfModule mod_proxy.c>
  ProxyPreserveHost On
  ProxyPass /.well-known/assetlinks.json http://127.0.0.1:$PORT/.well-known/assetlinks.json
  ProxyPass /.well-known/ !
  ProxyPass / http://127.0.0.1:$PORT/ timeout=900
  ProxyPassReverse / http://127.0.0.1:$PORT/
  RequestHeader set X-Forwarded-Proto "$scheme"
</IfModule>
CONF
  files+=("$folder/newsoft-learn.conf")
done
undo() {
  rm -f "${files[@]}"
  "$CP/scripts/rebuildhttpdconf" >/dev/null 2>&1 || true
}
if ! "$CP/scripts/rebuildhttpdconf" || ! "$HTTPD" -t; then
  undo
  stop "Apache rejected the new settings, so they were removed. Other sites are unchanged. Send the lines above to enquiry@new-soft-group.net."
fi
"$CP/scripts/restartsrv_httpd" || { undo; "$CP/scripts/restartsrv_httpd" || true; stop "Apache did not restart with the new settings, so they were removed."; }

say "Requesting the HTTPS certificate through AutoSSL"
"$CP/bin/autossl_check" --user="$OWNER" >/dev/null 2>&1 || echo "AutoSSL did not run. In cPanel open SSL/TLS Status and run AutoSSL for $HOST and $ALIAS."

say "Checks"
for name in "$HOST" "$ALIAS"; do
  getent ahostsv4 "$name" >/dev/null 2>&1 \
    || echo "WARNING: $name does not resolve yet. Add an A record for it in the newsoftplc.net DNS zone, pointing to this server."
done
code="$(curl -sk -o /dev/null -w '%{http_code}' --resolve "$HOST:443:127.0.0.1" "https://$HOST/health/" || true)"
if [ "$code" = "200" ]; then
  echo "Apache is serving the application: https://$HOST/health/ returned 200 on this server."
else
  echo "WARNING: https://$HOST/health/ returned '$code' on this server. If the certificate is still being issued, wait a few minutes and open the address in a browser."
fi

# Shown once: the private link with which the first administrator creates
# their own account. Nothing is printed when an administrator already exists.
runuser -u learn -- bash -c "cd '$DIR' && source .venv/bin/activate && python manage.py invite --role admin --first-admin"
