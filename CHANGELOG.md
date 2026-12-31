# Changelog

## 2.8.0 · 31 December 2026: Android app, terms of use, reports and blocking

- **Android app** in `android/`, built by the *Android app* workflow. See `android/README.md`.
- **Public pages that Google Play requires.** The privacy notice, and a new page on deleting an account, open without signing in. The sign-in page does not link to them. Everything else stays hidden.
- **Terms of use** at `/terms/`, accepted once by everyone before using the platform, with rules on content and child safety.
- **Report** beside every message, topic and reply, and on course pages. Learn App administrators and the institution administrator review reports at `/reports/`: remove the content, suspend the account, or close.
- **Block** a person: private messages stop both ways and their posts are hidden. Undo at `/blocked/`.
- **App link file** at `/.well-known/assetlinks.json`, set with `ANDROID_CERT_SHA256`.

## 2.7.0 · 20 December 2026: institutions, faculties, departments and the student list

- **One chain of invitations.** Learn App invites each institution through one person, the institution administrator. The institution administrator adds the faculties and invites each Dean. Each Dean adds the departments and invites each Head of Department. Each Head of Department invites the lecturers and keeps the department's student list. Lecturers pick their students from that list.
- **Institution page** (`/institution/`) and **Faculty page** (`/faculty/`): add a faculty or department, invite its Dean or Head, see waiting invitations and counts.
- **Department student list.** The Head of Department adds one student or uploads up to 300 at a time: name, email address, registration number and level. Each student gets a private link and is active on creating the account. The list downloads as CSV.
- **Class register.** Lecturers tick students from the department list, by level if they wish; students not yet registered join the course when they register. A lecturer can remove a student from a course, and can still invite a single student from outside the list, who waits for activation.
- **New manual** for institution administrators, Deans and Heads of Department, on the site and as PDF and small web page. The student and lecturer manuals, the description page and the hosting guide are updated.
- The administrator can still invite any role under Invitations, and `manage.py invite` accepts `--role institution` and `--role dean --faculty`.

## 2.6.0 · 20 December 2026: password reset by email, slow connections, downloadable manuals

- **Forgotten password.** A link on the sign-in page sends a private reset link to the email address on the account. It works once, for two hours. The answer is the same for any address, requests are limited, and a reset clears a sign-in lockout. It needs the mail settings.
- **Slow connections.** Pages and data are compressed; styles and scripts are compressed, versioned and kept by the browser for 30 days; recordings load only when played; a form is sent once however often its button is pressed; pages point to the text-only library on 2G and data-saving connections.
- **Downloadable manuals.** The student manual, the lecturer manual and the guide for blind users each download as a PDF and as one small self-contained web page, from the manual pages and from Help.
- Review: installed packages checked again against the public vulnerability database with no findings; new code checked for unescaped output and unprotected forms.

## 2.5.0 · 20 December 2026: Student ID, activation, class register, hidden from the public

- **Student registration number.** Lecturers invite each student with name, email address and registration number. The student must type the same number to create the account. It is unique within an institution, can be used to sign in, and appears on attendance, grades, marking and the similarity report and in their downloads.
- **Activation.** A student invited into a course waits until the lecturer or the Head of Department activates the account. Either can deactivate and reactivate.
- **Class register** for each course, for its lecturer and the Head of Department: name, registration number, email, status, who activated and when, invitations not yet used, and a CSV download.
- **Hidden from the general public.** People who are not signed in and have not opened a valid invitation link see only a sign-in form. The description page, guide, manuals, install steps and privacy notice open for signed-in people and invitation holders only. Search engines are asked not to list the site.

## 2.4.0 · 20 December 2026: similarity check, offline copies, yearly subscription

- **Similarity (plagiarism) check.** Students can check an answer before handing in: 3 checks for each assignment, up to 2,500 words a check. The lecturer switches this on or off for each assignment. After work is handed in, the lecturer opens a similarity report for the whole class. Both compare with other answers to the same assignment and with the course readings, inside Learn App only; they do not search the internet. Students see only their own matching words, never another student's name or work.
- **Offline copies.** Uploaded recordings and readings can be saved inside the app and opened without internet from `/offline/`. Each copy is removed automatically 365 days after it was saved. The originals stay on the platform.
- **Yearly subscription for each institution**, 365 days, renewing automatically. With renewal switched off, the institution's people see “Access paused” after the last day; nothing is deleted.
- **Renewal notice 90 days ahead** on the front page of administration, and by a daily email to info.ntt@proton.me when a mail server is set.
- Manuals, the guide for blind users, the website page, the privacy notice and the hosting guide are updated.

## 2.3.1 · 20 December 2026

- Fixed: on the Home, Library and Messages screens the menu labels broke inside a word (“Hom e”, “Course s”) after Free books was added to the menu. The menu now moves to its own row on narrower screens and labels stay whole. The 44-state walkthrough was repeated and passed.

## 2.3.0 · 20 December 2026: final pilot release

- **Powered by Newsoft** appears at the bottom of every page: the public website, sign-in, help, manuals, the reader, course pages, Free books, the Department page, administration and error pages.
- Review before release: the last Replit settings were removed from `portal/settings.py` and `dev.sh`; the Publish workflow now runs only after a passing test run of a commit pushed to this repository's `main`; installed packages were checked against the public vulnerability database with no findings.
- No change to data or to any address.

## 2.2.0 · 20 December 2026: live pilot, publishing from GitHub, manuals

- **Live pilot.** The Replit configuration, the demonstration builder and the old pilot guide are removed. The repository ships no demonstration set-up; `DEMO_MODE` stays 0.
- **Public website** at `/`: what Learn App is, who it is for, how to join, help and contact, open without sign-in. Sign-in moved to its own button; everything with records stays behind sign-in.
- **User manuals**, open to everyone and printable: students at `/manual/students/`, lecturers at `/manual/lecturers/`, with a help index at `/help/`.
- **Publishing from GitHub without Replit.** `.github/workflows/tests.yml` runs the tests on every commit. `.github/workflows/publish.yml` then runs the new `deploy/update.sh` on the server over SSH (backup, update, database changes, restart, health check, return to the previous code if the service does not answer).
- `PILOT.md`: checklist for starting the pilot. `README.md` rewritten, with a map of every editable HTML page.

## 2.1.0 · 20 December 2026: guide for blind users and Free books

- **Guide for blind and low-vision users** at `/guide/`, open without signing in and linked from the sign-in page, every page footer, invitations and the Accessibility page. It covers turning on a screen reader, how pages are arranged, keys and gestures for NVDA, JAWS, TalkBack and VoiceOver, creating an account, reading and listening, live classes, the private reason for absence, assignments, grades and Free books, with a section for lecturers on publishing material a screen reader can read.
- **Free books** at `/books/` for every signed-in student, lecturer and Head of Department. It starts with ten free collections shown to every institution: OpenStax, Open Textbook Library, Directory of Open Access Books, OAPEN Library, Project Gutenberg, LibriVox, African Journals Online, NOUN e-Courseware, Wikibooks and MIT OpenCourseWare. Search by title, author or subject and filter by type.
- Lecturers and Heads of Department can add a free book for their own institution, as a file (EPUB, Word, text, web page, braille, MP3, ZIP or PDF, up to `BOOK_MAX_MB`, default 60) or a link, after confirming that it may be shared freely. Administrators add books for every institution, on the page or in administration. Files are private to signed-in members.
- **All tertiary institutions in Nigeria.** Each institution now has a type: university, polytechnic, monotechnic, college of education, college of health, or other. Wording throughout no longer assumes a university.

## 2.0.1 · 20 December 2026: address

- Learn App is served only at `https://www.learn.newsoftplc.net` on the Bluehost server. `learn.newsoftplc.net` redirects to it. The address `learn.new-soft-group.net` from 2.0.0 is no longer used and is refused. The enquiry address stays enquiry@new-soft-group.net.

## 2.0.0 · 20 December 2026: Learn App

- Renamed to **Learn App**, served only at `https://www.learn.newsoftplc.net`, enquiries to enquiry@new-soft-group.net.
- **Roles.** New Head of Department role and departments. Administrators invite Heads of Department and other administrators; Heads of Department invite lecturers one at a time or by uploading the full list; lecturers invite students. The first administrator invitation is tied to info.ntt@proton.me.
- **Sign in with email address** or username.
- **Course pages** in the style of a learning management system: overview and announcements, readings, recordings, live classes, discussions, assignments and grades.
- **Recordings.** Video or audio upload (with captions file) or a link, always with a transcript or description. Files are private and streamed with seeking.
- **Live classes.** One-button join into a private room on a Jitsi-compatible server (kMeet by default), or another meeting link.
- **Attendance.** Recorded on joining, correctable by the lecturer, downloadable as CSV. A student can give a reason for absence that only the lecturer can read.
- **Assignments and grades.** Text, document, braille or audio answers; marks and feedback; a private grades page for each student; gradebook and CSV for the lecturer.
- **Discussions** for each course, moderated by the lecturer.
- **Accessibility.** All new pages are plain server-rendered HTML that works without scripting, with an Accessibility page for text size, contrast, dark theme and spacing.
- Installable on iPhone, Android and computers, with instructions at `/install/`.
- Personal data download now includes discussion posts, assignments, marks and attendance.

## 1.4.0 · 20 December 2026

- Bluehost hosting: `deploy/install-bluehost.sh` installs on a cPanel and WHM server with root access and connects only the `learn.newsoftplc.net` site to the application through Apache.
- A private server may keep accounts in one SQLite file (`DATABASE_URL=sqlite:///data/learn.sqlite3`). `python manage.py backup` makes a safe nightly copy.

## 1.3.0 · 19 December 2026

- **Invitation only.** There is no public registration and no public demonstration on the private server. Administrators invite lecturers, students and other administrators; lecturers invite students to their own courses. Each invitation is a private link that works once and expires after 14 days. Only a hash of the link is stored.
- The first administrator is created from a single-use link printed by the installer, so no password is ever issued by an operator.
- Invitations are emailed when a mail server is configured (`EMAIL_HOST`); otherwise the inviter copies the link.
- The private server now keeps accounts in a local PostgreSQL database created by the installer.
- The mobile number was removed from every page and setting.

## 1.2.0 · 19 December 2026

- The published service answers at `https://www.learn.newsoftplc.net` only. Other host names are refused and the bare name redirects.
- API responses carry `Cross-Origin-Resource-Policy: same-origin`. The API description is served at `/api/openapi.json`.
- Private-server hosting: `.env` settings file, `deploy/setup.sh`, `passenger_wsgi.py` for cPanel, systemd and nginx examples, `DEPLOY.md`.

## 1.1.0 · 18 December 2026

### Added
- Demonstration mode with a private, fictional sample class per visitor (`bash start.sh demo`).
- Lecturers: edit a published reading (`POST /api/revise/`), structure check, needs-reply filter, copy join code, reading totals.
- Students: saved drafts, dark theme, reading status in the library, text-only questions and replies (`/text/messages/`), download of own records (`GET /api/export/`).
- Security: forced change of issued passwords, hourly limits (HTTP 429), audit record, retention command, JSON response for failed CSRF checks on the API.
- Privacy notice at `/privacy/`, app manifest and icons, branded 403, 404 and 500 pages.
- Server audio is cached after first conversion.

### Changed
- `/` shows the sign-in page to signed-out visitors instead of redirecting.
- Display preferences now apply on the sign-in and text-only pages.

### Database
- Migration `0003_security_and_revision` adds `Person.must_change`, `Material.revised` and `AuditEvent`.

## 1.0.0 · 18 December 2026
- Pilot release.
