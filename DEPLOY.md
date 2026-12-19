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
- PostgreSQL. The VPS installer adds it. On cPanel create a PostgreSQL database and put its address in `DATABASE_URL` in `.env` before running `deploy/setup.sh`.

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

The installer adds the packages it needs (including PostgreSQL), places the app in `/srv/newsoft-learn` under its own `learn` user, starts it as the `newsoft-learn` service on a local port (8017), adds one nginx site and requests the HTTPS certificate. It does not change other sites on the server. If the DNS records are not ready it stops before the certificate step and prints the records to add. Run it again at any time to update.

It stops without changing anything if the server runs cPanel or if another web server such as Apache holds port 80. In that case proxy `www.learn.newsoftplc.net` to `127.0.0.1:8017` from that web server, sending the `Host` and `X-Forwarded-Proto` headers.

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

Accounts, readings and messages are kept in the local PostgreSQL database `newsoft_learn`, which only the `learn` system user can open. Back it up daily, for example `sudo -u learn pg_dump newsoft_learn | gzip > learn-$(date +%F).sql.gz`, and keep copies off the server. Agree a retention period with each institution and apply it with `python manage.py purge --days N`.

## Public demonstration instead

Set `DEMO_MODE=1` in `.env` and restart. This replaces sign-in with a fictional sample class for every visitor and must never be combined with real records.
