#!/usr/bin/env bash
# Install or update Learn App on a Linux VPS, served only at
# https://learn.new-soft-group.net. Run as root:
#
#   curl -fsSL https://raw.githubusercontent.com/Newsoft4/Newsoft4-newsoft-learn-/main/deploy/install.sh | sudo bash
#
# Safe to run again: it updates the code and restarts the service.
# It adds one nginx site and one system service and leaves other sites alone.
# Requesting the HTTPS certificate accepts the Let's Encrypt subscriber terms.
set -euo pipefail

HOST="learn.new-soft-group.net"
ALIAS="www.learn.new-soft-group.net"
REPO="https://github.com/Newsoft4/Newsoft4-newsoft-learn-"
DIR="/srv/newsoft-learn"
PORT="${LEARN_PORT:-8017}"
EMAIL="${CERT_EMAIL:-enquiry@new-soft-group.net}"

say() { printf '\n== %s\n' "$*"; }
stop() { printf '\nSTOPPED: %s\n' "$*" >&2; exit 1; }

[ "$(id -u)" = "0" ] || stop "Run this as root (use sudo)."
if [ -d /usr/local/cpanel ]; then
  stop "This server runs cPanel. Run deploy/install-bluehost.sh instead. See DEPLOY.md."
fi

say "Installing system packages"
if command -v apt-get >/dev/null; then
  export DEBIAN_FRONTEND=noninteractive
  apt-get update -y
  apt-get install -y git curl nginx python3 python3-venv certbot python3-certbot-nginx
elif command -v dnf >/dev/null; then
  dnf install -y epel-release || true
  dnf install -y git curl nginx certbot python3-certbot-nginx
  dnf install -y python3.12 || dnf install -y python3.11 || dnf install -y python3
else
  stop "Unsupported system. Use Ubuntu, Debian, AlmaLinux or Rocky Linux."
fi

PY=""
for v in python3.13 python3.12 python3.11 python3.10 python3; do
  if command -v "$v" >/dev/null && "$v" -c 'import sys; sys.exit(sys.version_info < (3, 10))'; then
    PY="$v"
    break
  fi
done
[ -n "$PY" ] || stop "Python 3.10 or newer is required and was not found."

# Another web server on port 80 would clash with nginx.
if command -v ss >/dev/null; then
  holders="$(ss -ltnpH 'sport = :80' 2>/dev/null || true)"
  if [ -n "$holders" ] && printf '%s\n' "$holders" | grep -vq nginx; then
    stop "Port 80 is used by another web server (for example Apache). Proxy $HOST to 127.0.0.1:$PORT from that server instead. See DEPLOY.md."
  fi
fi
if command -v ss >/dev/null && ss -ltn 2>/dev/null | grep -qE "127\.0\.0\.1:$PORT |\*:$PORT |0\.0\.0\.0:$PORT "; then
  systemctl is-active --quiet newsoft-learn || stop "Port $PORT is in use. Run again with LEARN_PORT set to a free port."
fi

say "Fetching the application"
id learn >/dev/null 2>&1 || useradd --system --no-create-home --home-dir "$DIR" --shell /usr/sbin/nologin learn
mkdir -p "$DIR"
chown learn: "$DIR"
if [ -d "$DIR/.git" ]; then
  runuser -u learn -- git -C "$DIR" pull --ff-only
else
  runuser -u learn -- git clone "$REPO" "$DIR"
fi
chmod 750 "$DIR"

say "Preparing PostgreSQL"
# Real accounts are kept in a local PostgreSQL database that only the "learn"
# system user can open. It has no password and is not reachable from outside.
[ -f "$DIR/.env" ] || runuser -u learn -- bash -c "cd '$DIR' && cp deploy/env.example .env && chmod 600 .env"
if grep -q '^DATABASE_URL=postgresql:///newsoft_learn' "$DIR/.env"; then
  if command -v apt-get >/dev/null; then
    apt-get install -y postgresql
  else
    dnf install -y postgresql-server
    [ -f /var/lib/pgsql/data/PG_VERSION ] || postgresql-setup --initdb
  fi
  systemctl enable --now postgresql
  cd /tmp
  runuser -u postgres -- psql -tAc "SELECT 1 FROM pg_roles WHERE rolname='learn'" | grep -q 1 \
    || runuser -u postgres -- createuser learn
  runuser -u postgres -- psql -tAc "SELECT 1 FROM pg_database WHERE datname='newsoft_learn'" | grep -q 1 \
    || runuser -u postgres -- createdb --owner=learn --encoding=UTF8 --template=template0 newsoft_learn
  cd - >/dev/null
fi

say "Preparing Python and the database"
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
for _ in $(seq 1 20); do
  curl -fsS -H "Host: $HOST" -H "X-Forwarded-Proto: https" "http://127.0.0.1:$PORT/health/" >/dev/null 2>&1 && break
  sleep 1
done
curl -fsS -H "Host: $HOST" -H "X-Forwarded-Proto: https" "http://127.0.0.1:$PORT/health/" >/dev/null \
  || stop "The application did not start. Read: journalctl -u newsoft-learn -n 50"

say "Configuring nginx"
if [ -d /etc/nginx/sites-available ]; then
  SITE=/etc/nginx/sites-available/newsoft-learn
  ln -sf "$SITE" /etc/nginx/sites-enabled/newsoft-learn
else
  SITE=/etc/nginx/conf.d/newsoft-learn.conf
fi
if [ ! -f "$SITE" ] || ! grep -q "managed by Certbot" "$SITE"; then
  sed "s/127.0.0.1:8017/127.0.0.1:$PORT/" "$DIR/deploy/nginx.conf" > "$SITE"
fi
command -v setsebool >/dev/null && setsebool -P httpd_can_network_connect 1 || true
if command -v ufw >/dev/null && ufw status | grep -q "Status: active"; then ufw allow 80,443/tcp; fi
if command -v firewall-cmd >/dev/null && firewall-cmd --state >/dev/null 2>&1; then
  firewall-cmd --permanent --add-service=http --add-service=https && firewall-cmd --reload
fi
nginx -t
systemctl enable nginx >/dev/null
systemctl reload nginx || systemctl restart nginx

say "Requesting the HTTPS certificate"
MINE="$(curl -fsS4 https://api.ipify.org || true)"
ready=1
for name in "$HOST" "$ALIAS"; do
  got="$(getent ahostsv4 "$name" | awk 'NR==1{print $1}')"
  if [ -z "$got" ] || { [ -n "$MINE" ] && [ "$got" != "$MINE" ]; }; then
    echo "DNS for $name points to '${got:-nothing}', not this server (${MINE:-unknown})."
    ready=0
  fi
done
if [ "$ready" = "1" ]; then
  certbot --nginx -d "$HOST" -d "$ALIAS" --redirect --non-interactive --agree-tos -m "$EMAIL"
  say "Done. https://$HOST/health/ should return OK."
else
  cat <<NOTE

The application is installed and running, but it is not public yet.
Add these two DNS records in the new-soft-group.net zone:

  A   learn       ${MINE:-<this server's IP>}
  A   www.learn   ${MINE:-<this server's IP>}

Wait until they resolve, then run this installer again to add HTTPS.
NOTE
fi

# Shown once: the private link with which the first administrator creates
# their own account. Nothing is printed when an administrator already exists.
if ! grep -q '^DEMO_MODE=1' "$DIR/.env"; then
  runuser -u learn -- bash -c "cd '$DIR' && source .venv/bin/activate && python manage.py invite --role admin --first-admin"
fi
