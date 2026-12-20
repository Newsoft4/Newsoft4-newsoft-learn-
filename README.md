# Learn App

An accessible learning platform for tertiary institutions in Nigeria (universities, polytechnics, monotechnics, colleges of education and colleges of health). It is built first for blind and low-vision students and is usable by every student.

This is the live platform for the pilot. It contains no demonstration data.

| | |
|---|---|
| Address | https://www.learn.newsoftplc.net (the only address it answers at) |
| Hosting | Bluehost VPS or dedicated server, installed from this repository |
| Enquiries | enquiry@new-soft-group.net |
| First administrator | info.ntt@proton.me |
| Devices | Any browser; installs to the home screen on iPhone, Android, Windows, Mac and Chromebook |

## What it does

- **Hidden from the general public.** A stranger sees only a sign-in form. The description page at `/`, the guide and the manuals open for signed-in people and for anyone who has opened a valid invitation link.
- **Invitation only, in one chain.** The platform administrator invites each institution's administrator. The institution administrator adds faculties and invites Deans. Deans add departments and invite Heads of Department. Heads of Department invite lecturers, one at a time or as a full list, and keep the department's student list (name, email, registration number, level). Lecturers pick their students from that list for each course, and can invite a single student from outside it. There is no public registration.
- **Readings** with read-aloud, bookmarks, a text-only version and private questions to the lecturer.
- **Course pages**: announcements, recordings with transcripts, live classes, attendance with a private reason for absence, discussions, assignments, marking and grades.
- **Similarity check** for students before handing in (3 checks, 2,500 words) and a similarity report for lecturers afterwards, comparing work inside Learn App.
- **Offline copies** of recordings and readings inside the app, removed automatically after 365 days.
- **Yearly subscription** for each institution with automatic renewal, and a notice to the administrator 90 days before a year ends.
- **Free books**: ten free collections for every institution, plus free books added by each institution.
- **Forgotten password** reset by a link emailed to the account's address (needs the mail settings).
- **Slow connections**: compressed pages, about 50 KB on a first visit and 2 to 4 KB afterwards, text-only pages, offline copies.
- **Help**: guide for blind and low-vision users (`/guide/`), student manual (`/manual/students/`), lecturer manual (`/manual/lecturers/`), open to signed-in people and invitation holders, and printable.

## Publish from GitHub

GitHub holds the code. The application itself runs on the Bluehost server, because it needs Python and a database. GitHub Pages cannot run it.

1. **First installation** (once): on the server, as root, run the two lines in `DEPLOY.md`. The installer downloads this repository and starts the service.
2. **Every later change**: commit to the `main` branch. The `Tests` workflow runs. When it passes, the `Publish` workflow connects to the server and runs `deploy/update.sh`, which backs up the database, updates the code, applies database changes and restarts the service.

Publishing needs three repository secrets, described in `DEPLOY.md` under “Publish from GitHub”. Until they are set, the Publish workflow does nothing. The same update can always be run by hand on the server: `bash /srv/newsoft-learn/deploy/update.sh`.

## Where everything is

All pages are ordinary, readable HTML files. Nothing is compiled, minified or locked: edit a file, commit, and it is published.

| Path | Contents |
|---|---|
| `templates/campus/welcome.html` | The description page shown to invited and signed-in people |
| `templates/campus/guide.html` | Guide for blind and low-vision users |
| `templates/campus/manual_students.html`, `manual_lecturers.html` | The two user manuals |
| `templates/campus/help.html`, `install.html`, `templates/privacy.html` | Help index, install steps, privacy notice |
| `templates/login.html`, `invite.html` | Sign-in and invitation pages |
| `templates/campus/*.html` | Course pages, Free books, Department page |
| `templates/index.html`, `static/app.js` | The reader (Home, Library, Messages) |
| `static/style.css`, `static/basic.js` | Appearance and the small page script |
| `static/manifest.webmanifest`, `static/icon-*.png` | Installable app name and icons |
| `classroom/` | Data model, access rules, pages, administration, tests |
| `portal/` | Settings, addresses, security headers |
| `deploy/` | Installers, `update.sh`, settings example |
| `.github/workflows/` | `tests.yml` and `publish.yml` |
| `docs/manuals/` | The downloadable PDF manuals, printed from the manual pages |
| `docs/Newsoft_Learn_API.json` | Description of the reader's JSON API |

Wording on any page can be changed by editing its HTML file. Keep one `<h1>` per page, keep headings in order, and give every link and button text that says what it does, so that the pages stay usable with a screen reader.

## Work on it locally

```
git clone https://github.com/Newsoft4/Newsoft4-newsoft-learn-
cd Newsoft4-newsoft-learn-
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
python manage.py migrate
python manage.py test
python manage.py invite --role admin     # prints a link; open its path on 127.0.0.1:8000
python manage.py runserver
```

## Documents

- `DEPLOY.md`: installation, publishing from GitHub, settings, backups.
- `PILOT.md`: checklist for starting the pilot with real institutions.
- `VERIFICATION.md`: what has been tested and what has not.
- `CHANGELOG.md`: history of releases.
