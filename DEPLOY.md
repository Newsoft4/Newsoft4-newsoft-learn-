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
- A database. The Bluehost installer uses one SQLite file on the server disk. The plain VPS installer adds PostgreSQL.

## Option A: Bluehost VPS or dedicated server (cPanel and WHM, root access)

1. In cPanel, under Domains, create the subdomain `learn.newsoftplc.net`. cPanel adds `www.learn.newsoftplc.net` as its alias. If the DNS zone is not on this server, add A records for `learn` and `www.learn` pointing to it.
2. Sign in over SSH as root and run:

   ```
   curl -fsSL https://raw.githubusercontent.com/Newsoft4/Newsoft4-newsoft-learn-/main/deploy/install-bluehost.sh | bash
   ```

The installer places the app in `/srv/newsoft-learn` under its own `learn` user, starts it as the `newsoft-learn` service on 127.0.0.1:8017, and adds two Apache include files so that only the `learn.newsoftplc.net` site is passed to it. It then asks AutoSSL for the certificate, adds a nightly database backup and prints the first administrator link. Other sites on the server are not changed, and if Apache rejects the new settings they are removed again.

Accounts are kept in one database file, `/srv/newsoft-learn/data/learn.sqlite3`, with nightly copies in `data/backups`. Copy those backups off the server.

Shared Bluehost hosting cannot run the application: it needs root access and Python 3.10 or newer (AlmaLinux 8 or newer, or Ubuntu 22.04 or newer).

To undo: `systemctl disable --now newsoft-learn`, delete the two `newsoft-learn.conf` files under `/etc/apache2/conf.d/userdata/`, then run `/usr/local/cpanel/scripts/rebuildhttpdconf` and restart Apache.

## Option B: VPS (Ubuntu, Debian, AlmaLinux or Rocky Linux)

1. In the `newsoftplc.net` DNS zone add two A records, `learn` and `www.learn`, pointing to the VPS IP address.
2. Sign in to the VPS as root and run:

   ```
   curl -fsSL https://raw.githubusercontent.com/Newsoft4/Newsoft4-newsoft-learn-/main/deploy/install.sh | sudo bash
   ```

The installer adds the packages it needs (including PostgreSQL), places the app in `/srv/newsoft-learn` under its own `learn` user, starts it as the `newsoft-learn` service on a local port (8017), adds one nginx site and requests the HTTPS certificate. It does not change other sites on the server. If the DNS records are not ready it stops before the certificate step and prints the records to add. Run it again at any time to update.

It stops without changing anything if the server runs cPanel (use Option A) or if another web server such as Apache holds port 80. In that case proxy `www.learn.newsoftplc.net` to `127.0.0.1:8017` from that web server, sending the `Host` and `X-Forwarded-Proto` headers.

Useful commands: `systemctl status newsoft-learn`, `journalctl -u newsoft-learn -n 50`.

## After it is live

- `/health/` returns `OK`. The first page is the sign-in page. There is no registration form.
- `http://` and the bare host name both land on `https://www.learn.newsoftplc.net`.
- To update on a VPS run the installer again. On cPanel: `git pull`, `bash deploy/setup.sh`, then Restart.

## Invitations

The platform is invitation only for lecturers and students.

1. The installer ends by printing one **administrator invitation link**. Open it, choose your own username and password, and you are signed in to administration. The link works once.
2. In administration add the **Institution**, then under **Invitations** add one for each lecturer (role, institution, name, optional email). The private link is shown once after saving. Send it to the lecturer.
3. Each lecturer creates a course, opens **Students** on the course card and invites each student by name. The student opens the link, creates an account and is enrolled in that course.

Lost the first link, or need another administrator? On the server run:

```
cd /srv/newsoft-learn && sudo -u learn bash -c 'source .venv/bin/activate && python manage.py invite --role admin'
```

To have invitations emailed automatically, add `EMAIL_HOST`, `EMAIL_PORT`, `EMAIL_HOST_USER`, `EMAIL_HOST_PASSWORD` and `EMAIL_FROM` to `/srv/newsoft-learn/.env` and restart the service.

## Data and backups

On Bluehost, accounts, readings and messages are kept in `/srv/newsoft-learn/data/learn.sqlite3`, copied nightly to `data/backups` (newest 14 kept) by `python manage.py backup`. On a plain VPS they are in the local PostgreSQL database `newsoft_learn`; back it up with `sudo -u learn pg_dump newsoft_learn | gzip > learn-$(date +%F).sql.gz`. In both cases keep copies off the server. Agree a retention period with each institution and apply it with `python manage.py purge --days N`.

## Public demonstration instead

Set `DEMO_MODE=1` in `.env` and restart. This replaces sign-in with a fictional sample class for every visitor and must never be combined with real records.
