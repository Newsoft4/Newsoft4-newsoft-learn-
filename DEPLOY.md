# Hosting Learn App at www.learn.newsoftplc.net

The published service answers at **https://www.learn.newsoftplc.net only**.

- Requests under any other host name are refused with HTTP 400.
- `learn.newsoftplc.net` only redirects to the address above.
- The API accepts same-origin requests only and sends no cross-origin (CORS) permission.
- There is no public registration. Every account starts from an invitation.

To publish under a different address, set `SITE_HOST` in `.env`.

## What the server needs

- Linux with root access and Python 3.10 or newer (AlmaLinux 8 or newer, or Ubuntu 22.04 or newer).
- HTTPS for `www.learn.newsoftplc.net` and `learn.newsoftplc.net`.
- DNS: A records for `learn` and `www.learn` in the `newsoftplc.net` zone, pointing to the server.
- Disk space for recordings and student work (`/srv/newsoft-learn/data/media`). Each uploaded recording may be up to 300 MB.

## Option A: Bluehost VPS or dedicated server (cPanel and WHM)

1. In cPanel, under Domains, create the subdomain `learn.newsoftplc.net`. cPanel adds `www.learn.newsoftplc.net` as its alias.
2. Sign in over SSH as root and run:

   ```
   U=https://raw.githubusercontent.com/Newsoft4/Newsoft4-newsoft-learn-/main/deploy
   curl -fsSL "$U/install-bluehost.sh" | bash
   ```

The installer places the app in `/srv/newsoft-learn` under its own `learn` user, starts it as the `newsoft-learn` service on 127.0.0.1:8017, adds two Apache include files so that only this site is passed to it, asks AutoSSL for the certificate, adds a nightly database backup and prints the first administrator link. Other sites are not changed, and if Apache rejects the new settings they are removed again.

Shared hosting cannot run the application.

## Option B: plain VPS with nginx (Ubuntu, Debian, AlmaLinux, Rocky Linux)

```
U=https://raw.githubusercontent.com/Newsoft4/Newsoft4-newsoft-learn-/main/deploy
curl -fsSL "$U/install.sh" | sudo bash
```

This installs nginx, PostgreSQL and a Let's Encrypt certificate. It stops without changing anything on a cPanel server (use Option A) or when another web server holds port 80.

## Publish from GitHub

GitHub holds the code; the server runs it. After the first installation, changes are published in one of two ways.

**By hand**, on the server as root:

```
bash /srv/newsoft-learn/deploy/update.sh
```

It backs up the database, fetches `main`, installs packages, applies database changes, restarts the service and checks `/health/`. If the service does not answer, it returns to the previous code.

A server installed before release 2.2 does not have `update.sh` yet. Run the installer command from Option A once more; it is safe to repeat.

**Automatically**, from GitHub Actions. The `Tests` workflow runs on every commit to `main`. When it passes, the `Publish` workflow runs `update.sh` on the server over SSH. Set it up once:

1. On your own computer make a key used only for this: `ssh-keygen -t ed25519 -f learn-deploy -N ""`.
2. On the server, add one line to `/root/.ssh/authorized_keys`. It limits the key to running the update and nothing else:

   ```
   command="bash /srv/newsoft-learn/deploy/update.sh",no-port-forwarding,no-agent-forwarding,no-X11-forwarding,no-pty ssh-ed25519 AAAA... learn-deploy
   ```

   Replace `ssh-ed25519 AAAA... learn-deploy` with the content of `learn-deploy.pub`.
3. In the GitHub repository open Settings, Secrets and variables, Actions, and add:

   | Secret | Value |
   |---|---|
   | `DEPLOY_HOST` | The server's IP address or name |
   | `DEPLOY_SSH_KEY` | The whole content of the private file `learn-deploy` |
   | `DEPLOY_KNOWN_HOSTS` | The output of `ssh-keyscan -t ed25519 SERVER` run from a trusted network |
   | `DEPLOY_USER`, `DEPLOY_PORT` | Only if not `root` and `22` |

4. Delete the private file from your computer once it is saved as a secret.
5. In the Actions tab open Publish and select Run workflow to test it.

Until `DEPLOY_HOST` and `DEPLOY_SSH_KEY` exist, the Publish workflow does nothing. If the server's SSH port is closed to the internet by a firewall, use the by-hand command instead. GitHub Pages cannot host Learn App, because it serves fixed files only and Learn App needs Python and a database.

## After it is live

- `https://www.learn.newsoftplc.net/health/` returns `OK`. The first page is the sign-in page.
- To update, run the same installer again.

## Who invites whom

1. The installer ends by printing the **administrator invitation link for info.ntt@proton.me** (change with `ADMIN_EMAIL`). Opening it creates the administrator account with that email address. The link works once.
2. **Invite each institution.** The administrator signs in at `/admin/`, adds the **Institution**, and under **Invitations** creates an invitation with role **Institution administrator** for one named person there. The same can be done from the server: `python manage.py invite --role institution --institution "University of Example" --name "..." --email ...`.
3. **The institution administrator** signs in to the **Institution** page (`/institution/`), adds each faculty, school or college, and invites its **Dean**.
4. **Each Dean** signs in to the **Faculty** page (`/faculty/`), adds the departments and invites each **Head of Department**.
5. **Each Head of Department** signs in to the **Department** page (`/department/`), invites lecturers one at a time or as a full list (name and email on each line, up to 300), and adds the **student list**: one student, or a CSV of up to 300 with full name, email address, registration number and level. Students on this list are active as soon as they create their account.
6. **Each lecturer** creates courses and, in the **Class register**, ticks the students from the department list who take each course.

The administrator can still add a faculty or department and invite a Dean, Head of Department, lecturer or student directly under **Invitations**, for an institution that needs help getting started. Each private link is shown once.

Every invitation is a private link that works once and expires after 14 days. Only a hash is stored. Lost the first link, or locked out? On the server run:

```
cd /srv/newsoft-learn && sudo -u learn bash -c 'source .venv/bin/activate && python manage.py invite --role admin --email someone@example.com'
```

To have invitations emailed automatically, add `EMAIL_HOST`, `EMAIL_PORT`, `EMAIL_HOST_USER`, `EMAIL_HOST_PASSWORD` and `EMAIL_FROM` to `.env` and restart the service. Without them, the person who invites copies the link and sends it.

## Live classes

A live class opens a private room on a Jitsi-compatible meeting server. The default is `kmeet.infomaniak.com`, which is free, needs no account and is hosted in Switzerland. The app creates an unguessable room name for each class, records attendance when a student joins, and opens the room in a new tab.

- To use your own Jitsi server, set `LIVE_SERVER=meet.example.org` in `.env`.
- `LIVE_EMBED=1` shows the room inside the app. Use it only with a server that permits embedding, such as your own Jitsi server.
- A lecturer can also paste a Zoom, Google Meet or Microsoft Teams link for a class.

## Hidden from the general public

Learn App does not present itself to the public. A person who is not signed in and has not opened a valid invitation link sees only a sign-in form with the words “private platform, by invitation only”. The description page, guide, manuals, install steps and privacy notice redirect to sign-in. Opening a valid invitation link unlocks those pages in that browser. Every response carries `X-Robots-Tag: noindex`, and `/robots.txt` disallows everything, so search engines are asked not to list the site.

The sign-in address itself has to stay reachable, or invited people could not sign in. To restrict it further, limit access by network in Apache or at the firewall.

## Students, registration numbers and activation

- A lecturer invites each student with name, email address and student registration number, in the course's **Class register** or the Students button on Home.
- The student must type the same registration number to create the account. The number is unique within an institution and can be used to sign in.
- The new account waits until the lecturer of the course or the Head of Department selects **Activate** in the Class register. Either can deactivate and reactivate later. Nothing is deleted.
- The Class register (`/c/<course>/register/`) is the record for each course, open to its lecturer and to the Head of Department, with a CSV download. Registration numbers also appear on attendance, grades, marking and the similarity report.
- Students who already had accounts before release 2.5 stay active. Their registration number can be entered in administration under People.

## Forgotten passwords

The sign-in page has a “Forgotten your password?” link. The person types the email address on the account and receives a private link that works once, for two hours. The page gives the same answer whether or not the address has an account, each address can ask three times an hour, and a successful reset clears any sign-in lockout.

**This needs the mail settings** (`EMAIL_HOST` and the others below). Until they are set, the page says that reset by email is not switched on, and an administrator resets passwords in administration.

## Slow connections

- Pages and data are sent compressed. Styles and scripts are stored compressed and kept by the browser for 30 days; their addresses carry the release number, so a new release is fetched at once.
- A first visit downloads about 50 KB (72 KB for the Home screen). Later pages are 2 to 4 KB each.
- Recordings do not start downloading until Play is pressed.
- A form is sent once, however often its button is pressed while waiting, and the page says “Sending”.
- On a 2G or data-saving connection the pages point to the text-only library and to offline copies.
- Each manual and the guide can be downloaded as a PDF or as one small web page.

## Subscriptions

Each institution has a subscription year of 365 days, starting on the day it is added. No payment is taken by Learn App.

- **Automatic renewal** is on by default: when the year ends, a new 365-day year starts by itself and nothing changes for users.
- To let a year end, open the institution in administration and untick “Renew automatically each year”. After the last day its people see an “Access paused” page when they sign in. **Nothing is deleted**, and public help pages and offline copies stay open. Tick the box again, or use the action “Start a new 365-day year from today”, to restore access at once.
- **Renewal notice, 90 days ahead.** The front page of administration lists every institution whose year ends within 90 days, with the date, the days left and what will happen. The installer also schedules `python manage.py renewals` daily, which emails the same list once for each institution and year to `ADMIN_EMAIL` (info.ntt@proton.me). The email needs the mail settings (`EMAIL_HOST` and the others below); without them the list is in administration only.

## Similarity check

Students can check an answer before handing in (3 checks for each assignment, 20 to 2,500 words each) when the lecturer leaves this switched on for the assignment. Lecturers open a similarity report after work is handed in. Both compare with other answers to the same assignment and with the course's readings, inside Learn App only. It does not search the internet or published books, so it does not replace a commercial plagiarism service.

## Offline copies

Students and lecturers can save uploaded recordings and readings inside the app on their device (`/offline/`). Each copy is removed by the app 365 days after it was saved. The originals on the server are not affected. A file cannot be placed in, or removed from, the phone's own Downloads folder by Learn App.

## Data and backups

- Bluehost: accounts and course records are in `/srv/newsoft-learn/data/learn.sqlite3`, copied nightly to `data/backups` (newest 14 kept).
- Plain VPS: they are in the local PostgreSQL database `newsoft_learn`. Back it up with `sudo -u learn pg_dump newsoft_learn | gzip > learn-$(date +%F).sql.gz`.
- Recordings, captions and student work are files in `/srv/newsoft-learn/data/media`. **Back up the whole `data` folder** and keep copies off the server.
- Agree a retention period with each institution and apply it with `python manage.py purge --days N`.

## Settings (`/srv/newsoft-learn/.env`)

| Variable | Purpose |
|---|---|
| `SITE_HOST` | The one address the service answers at. |
| `ADMIN_EMAIL` | Email address of the first administrator. |
| `SUPPORT_EMAIL` | Enquiry address shown on every page. |
| `DATABASE_URL` | `sqlite:///data/learn.sqlite3` or a `postgresql://` address. |
| `LIVE_SERVER`, `LIVE_EMBED` | Meeting server for live classes. |
| `VIDEO_MAX_MB`, `WORK_MAX_MB`, `BOOK_MAX_MB` | Upload limits for recordings (300), student work (20) and free books (60). |
| `EMAIL_*` | Optional mail server for invitations. |
| `DEMO_MODE` | Keep at 0. 1 replaces sign-in with a public fictional demonstration. |

Restart after a change: `sudo systemctl restart newsoft-learn`. Logs: `journalctl -u newsoft-learn -n 100`.
