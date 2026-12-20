# Learn App

An accessible learning platform for tertiary institutions in Nigeria (universities, polytechnics, monotechnics, colleges of education and colleges of health), designed first for blind and low-vision students and usable by everyone: course readings with read-aloud, recordings with transcripts, live classes, discussions, assignments, grades and private questions to lecturers.

- **Invitation only.** Administrators invite Heads of Department and other administrators. Heads of Department invite lecturers, singly or by uploading the full list. Lecturers invite students.
- **One address.** https://www.learn.newsoftplc.net. Enquiries: enquiry@new-soft-group.net.
- **Every device.** A web app that installs to the home screen on iPhone, Android, Windows, Mac and Chromebook.

Hosting and operation: `DEPLOY.md`. What has been tested: `VERIFICATION.md`. History: `CHANGELOG.md`.

The sections below describe earlier releases, when the product was called Newsoft Learn.

## What changed in release 1.1

- **Demonstration mode.** `bash start.sh demo` (the default Replit publish command) runs a public demonstration with fictional data. Each visitor gets a private sample class that is removed after 24 hours. There are no passwords, no administration site and no real records, so it needs no secrets and no PostgreSQL.
- **Students.** Unsent questions survive a lost connection, a dark theme joins high contrast, the library shows where you stopped, and the text-only pages now include questions and replies without JavaScript. Students can download their own records.
- **Lecturers.** Correct a published reading in place, check the section structure before publishing, filter conversations that need a reply, copy the join code, and see how many students opened or completed each reading as totals.
- **Security.** Passwords issued by an operator must be replaced at first sign-in. Hourly limits apply to messages, join codes, imports and speech. An audit record of access events (never message text) appears in administration. `python manage.py purge --days N` applies a retention schedule. A plain-language privacy notice is at `/privacy/`.
- **Branding.** Newsoft contact email and privacy link on every page, installable app icons, and accessible error pages.

See `CHANGELOG.md` and `VERIFICATION.md`. The OpenAPI file is `docs/Newsoft_Learn_API.json`.

## Host at www.learn.newsoftplc.net

Outside Replit the service is locked to `https://www.learn.newsoftplc.net` and is invitation only for lecturers and students: there is no public registration. Follow `DEPLOY.md` for cPanel or a VPS. One command, `bash deploy/setup.sh`, prepares the server.

## Publish the demonstration on Replit

1. In Replit choose Import code, then GitHub, and select this repository. Keep the supplied `.replit` file.
2. Select Run to preview. Open the preview in its own browser tab, because the app refuses to load inside a frame.
3. Select Publish and choose Reserved VM. Check the displayed cost. Keep the build command `python -m pip install -r requirements.txt` and the run command `bash start.sh demo`.
4. Open the published address. `/health/` returns OK and the first page offers the student and lecturer roles.

The demonstration stores its sample classes in a local SQLite file that is recreated on each publish. To run a pilot with real accounts, remove `DEMO_MODE` from `.replit`, change the run command to `bash start.sh`, provision PostgreSQL and set the secrets in the table below.

## Development

Use Linux with Python 3.12 and pip. On Replit open the private imported project in a separate tab. Use the supplied Run button or run `bash dev.sh`. Django’s development server binds to port 8000. On your computer use a fresh virtual environment. For a loopback-only run use the following commands in the project root.

```sh
python3.12 -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements.txt
python manage.py migrate --noinput
python manage.py collectstatic --noinput
python manage.py training
python manage.py runserver 127.0.0.1:8000
```

On an empty, isolated development database `training` prints unique, generated credentials once. Test the interaction between amina and teacher1. It refuses to run on a populated database or in production. For a blank institution setup, omit training and use `python manage.py createsuperuser`. In development only, SQLite is used when DATABASE_URL is absent. Do not mix training and production records.

In the Shell, `python manage.py test` runs the backend suite against a temporary test database. For PostgreSQL use a dedicated test server and account with permission to create a test database. Avoid testing against a production URL. A development server that cannot create a temporary database can run tests using `env -u DATABASE_URL python manage.py test`.

To rebuild the self-contained fictional demo, run `python preview/build.py Newsoft_Learn_Demo.html`. It includes a simulated in-memory adapter and pre-generated English backup audio, and sends no application requests. Device voice selection may invoke a third-party voice service. Keep the demo out of the web root.

## Publishing

Deploy a single Reserved VM. Consult the guide for the step-by-step workflow. Verify Replit’s displayed compute costs, production database and secret settings. This project uses Django migrations at process start with Replit-managed schema synchronisation disabled. Run only one migration leader if moving to a cluster. Use `bash start.sh` as the web process. A production launch refuses to start without PostgreSQL, a long secret key and either first-run operator secrets or an existing administrator.

| Variable | Use |
| --- | --- |
| DATABASE_URL | Replit-managed production PostgreSQL URL. Verify manually supplied database transport settings with the provider. |
| DJANGO_SECRET_KEY | Stable and random, 50 or more characters. Keep in deployment secrets. |
| APP_HOSTS | Exact extra hostnames, comma-separated. Include the assigned Replit app hostname. The proposed Newsoft hostname is built in. |
| INITIAL_ADMIN and INITIAL_PASSWORD | Bootstrap only. Set a new account name and a strong password of at least 18 characters. Remove both after rotating the first password. |
| SUPPORT_EMAIL | Optional contact email shown in the footer and privacy notice. |
| DEMO_MODE | Set to 1 only for the fictional demonstration. Never combine with real records. |
| PORT | Defaults to 8000. |
| APP_ENV | The startup script sets production. Do not set production in a training workspace. |

The bootstrap command never resets an existing superuser. Use a distinct non-staff lecturer or student account for learning. Keep privileged operators limited to Newsoft’s authorised central staff. Built-in Django administration spans all institutions. Do not issue staff or superuser status to campus staff to delegate tenant management.

## Code map

- `portal/settings.py` configures database, authentication and proxy handling. `portal/urls.py` exposes pages and the same-origin API.
- `classroom/models.py` and `classroom/migrations/` define institutions, accounts, courses, readings, progress, threads and messages.
- `classroom/views.py` applies institution, enrolment and participant checks. `/api/state/` returns summaries. Reading and conversation bodies load on demand. Changes use CSRF-protected POSTs. Staff administration lives at `/admin/`.
- `classroom/extract.py` converts text-based files in a bounded subprocess. Uploaded originals use temporary storage. Only the reviewed, published text is stored in the course database. Uploads do not perform OCR. Consider an isolated conversion service and file screening before adding untrusted uploaders.
- `classroom/audio.py` creates English MP3 audio on request using eSpeak NG and an MP3 encoder. Each segment is up to 1,600 characters. A network connection is required for server audio. The live client first looks for a local English voice. Optional online voices may transmit text to their provider. Names, non-English terms, quantities and formulae need human review.
- `static/app.js` manages keyboard navigation, focus, speech, downloads and class messages. The active thread checks for replies every 45 seconds. Reading is intentionally uninterrupted. The separate `/text/` route supports reading without JavaScript.
- `preview/` contains development-only demo tooling. Account switching is absent from the live application. The self-contained HTML copy is separate from this source archive.

## Operations and boundaries

Use the app behind an HTTPS proxy that overwrites incoming X-Forwarded-Proto and only forwards requests on valid hostnames. Keep the application port private. The health path is `/health/`. Deployed Django sets secure cookies, a 12-hour session limit and same-origin application controls. Login throttling uses seven failures per username with a 15-minute cool-off. The deployment check flags username-only throttling (axes.W006). Rate-limit high-volume traffic, document conversion, audio and multi-account attempts at the trusted edge. Avoid a single blanket lockout for all accounts behind a campus proxy. HSTS covers the app host for 30 days. Django flags HSTS subdomain inclusion and preloading as off (security.W005 and W021). Those settings have wider operational consequences. Deliberately assess them with the domain owner before enabling.

Use a protected administrator entry point with MFA at the gateway. This version has no built-in MFA, campus SSO, automatic email password recovery, email notifications or end-to-end message encryption. A course code is a shared invitation within a single institution. Verify rosters, distribute codes privately and rotate them after exposure. Revocation blocks subsequent server access, without erasing previously downloaded or displayed text. Withdrawal retains database records. Conversations are visible in the application only to the enrolled student and the assigned lecturer. Operators with database access can read stored data.

Before real enrolment agree on allowed uses, data location, support, retention, incident procedures, approval for course texts, and backup requirements with the institution. Keep encrypted backups, verify restoration into an isolated environment, schedule `python manage.py clearsessions` and review sign-in records. Plan deletion of retired records under the agreed retention schedule. Before upgrading, backup the database and retain the prior build. Restore a matching database snapshot and code revision if a migration must be rolled back. Load-test expected simultaneous readers, particularly speech generation. Use a queue or protected audio cache if demand exceeds the pilot VM.

## Release verification

See `VERIFICATION.md`. Review actual pronunciation, reading order, browser controls and support workflows together with blind students. Automated checks cannot certify accessibility. No participation by any named university is implied.

## Components and documentation

DM Sans and Lucide artwork are included with licence texts in `static/`. Python packages are installed from the pinned direct dependencies in `requirements.txt`. Review upstream licences before redistribution, including [espeak-ng](https://github.com/espeak-ng/espeak-ng), [espeakng-loader](https://pypi.org/project/espeakng-loader/) and [lameenc](https://pypi.org/project/lameenc/). The optional speech process uses the native libraries installed by pip. No vendor binaries are included in this archive.

- [Django deployment checklist](https://docs.djangoproject.com/en/5.2/howto/deployment/checklist/)
- [Replit ZIP import](https://docs.replit.com/build/import-from-providers)
- [Publishing settings](https://docs.replit.com/features/project-setup/configuration)
- [Production database](https://docs.replit.com/features/data-and-storage/development-and-production)
- [Custom domains](https://docs.replit.com/features/publishing/custom-domains)
- [W3C Web Content Accessibility Guidelines 2.2](https://www.w3.org/TR/WCAG22/)

