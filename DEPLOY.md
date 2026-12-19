# Hosting Newsoft Learn at www.learn.newsoftplc.net

Outside Replit, the published service answers at **https://www.learn.newsoftplc.net only**.

- Requests under any other host name are refused with HTTP 400.
- `learn.newsoftplc.net` without `www` only redirects to the full address.
- The API accepts same-origin requests only. It sends no cross-origin (CORS) permission and marks every response `Cross-Origin-Resource-Policy: same-origin`.
- The API description is public at `/api/openapi.json`. Every other `/api/` path needs a signed-in session.

To publish under a different address later, set `SITE_HOST` in `.env`.

## What the server needs

- Linux with Python 3.10 or newer (3.12 recommended) and about 300 MB of disk.
- HTTPS for `www.learn.newsoftplc.net` and `learn.newsoftplc.net`.
- DNS: an A record (or CNAME) for `learn` and for `www.learn` in the `newsoftplc.net` zone, pointing to the server.
- For the demonstration: nothing else. For real accounts: PostgreSQL.

## Option A: cPanel (Setup Python App)

1. In cPanel create the subdomain `www.learn.newsoftplc.net` (and `learn.newsoftplc.net`), then run AutoSSL for both.
2. Open **Setup Python App** and create an application: Python 3.12, application root `newsoft-learn`, application URL `www.learn.newsoftplc.net`, startup file `passenger_wsgi.py`, entry point `application`.
3. Put the code in the application root. With Git Version Control, clone `https://github.com/Newsoft4/Newsoft4-newsoft-learn-`. Otherwise upload and extract the ZIP.
4. Open the cPanel Terminal, run the `source .../activate` command that Setup Python App shows, then:

   ```
   cd ~/newsoft-learn
   bash deploy/setup.sh
   ```

5. Select **Restart** in Setup Python App and open `https://www.learn.newsoftplc.net/health/`. It returns `OK`.

## Option B: VPS (Ubuntu, Debian, AlmaLinux or Rocky Linux)

1. In the `newsoftplc.net` DNS zone add two A records, `learn` and `www.learn`, pointing to the VPS IP address.
2. Sign in to the VPS as root and run:

   ```
   curl -fsSL https://raw.githubusercontent.com/Newsoft4/Newsoft4-newsoft-learn-/main/deploy/install.sh | sudo bash
   ```

The installer adds the packages it needs, places the app in `/srv/newsoft-learn` under its own `learn` user, starts it as the `newsoft-learn` service on a local port (8017), adds one nginx site and requests the HTTPS certificate. It does not change other sites on the server. If the DNS records are not ready it stops before the certificate step and prints the records to add. Run it again at any time to update.

It stops without changing anything if the server runs cPanel or if another web server such as Apache holds port 80. In that case proxy `www.learn.newsoftplc.net` to `127.0.0.1:8017` from that web server, sending the `Host` and `X-Forwarded-Proto` headers.

Useful commands: `systemctl status newsoft-learn`, `journalctl -u newsoft-learn -n 50`.

## After it is live

- `/health/` returns `OK`. The first page offers the student and lecturer demonstration roles.
- `http://` and the bare host name both land on `https://www.learn.newsoftplc.net`.
- To update on a VPS run the installer again. On cPanel: `git pull`, `bash deploy/setup.sh`, then Restart.

## Moving from the demonstration to real accounts

Edit `.env`: set `DEMO_MODE=0`, add `DATABASE_URL` for PostgreSQL, and add `INITIAL_ADMIN` and `INITIAL_PASSWORD` for the first sign-in. Run `bash deploy/setup.sh`, restart, sign in, choose a new password, then remove the two `INITIAL_` lines. Arrange backups and a retention schedule before real students use the service.
