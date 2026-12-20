# Pilot release verification

18 December 2026 · Newsoft Learn 1.0

## Executed locally

- All 12 Django tests in `classroom/tests.py` passed with SQLite and a temporary PostgreSQL instance. Coverage includes authentication, CSRF, institution boundaries, course membership, withdrawal and restoration, changes to access codes, bookmarks, unauthorised messages, read receipts, publication, uploads, restricted speech and administrator account provisioning.
- A temporary PostgreSQL instance was migrated from empty. Bootstrapping was followed by a launch of `start.sh` in production mode. Gunicorn served `/health/` and `/login/` successfully using the proposed hostname and simulated HTTPS proxy headers. Replit infrastructure and public certificates were outside this test.
- Two independent Chromium contexts signed in as a fictional student and lecturer. Tested keyboard access, reading navigation, a private question and reply, sign-out and sign-in, bookmark persistence, plain-text download, importing a text PDF, rejection of a blank PDF with an OCR prompt, publishing and checking the text-only library. The expected blank-PDF response was HTTP 400.
- Chrome’s test environment did not offer usable native speech. Authenticated fallback MP3 playback advanced, paused, resumed, changed speed and stopped. The standalone sample played its embedded audio and advanced into the following section. This verifies playback controls and audio availability. Accent, scientific terms and the clarity of each passage were not evaluated by a listener.
- The standalone demo exchanged messages between simulated student and lecturer views. High-contrast, enlarged and spaced layout checks included viewport widths 320, 375, 430, 700, 990 and 1150 pixels. No horizontal overflow was reported for the tested home, reading, library, inbox and conversation states in the final run.
- axe-core 4.14.1 run with WCAG A and AA tags for 2.0, 2.1 and 2.2 reported no violations on the sampled sign-in, home, reading, question dialog, conversation, lecturer, messages, library, publishing, text-only, mobile, preferences and high-contrast states. This was an automated scan of sampled states only.

## Checks for the pilot team

1. Confirm production secrets, database isolation, migration, backups, exact hostnames, reverse proxy and DNS, and review the three advisory warnings documented in the README. Check HTTPS with a clean browser and verify unrelated Newsoft services remain unchanged.
2. With two students in one course and an account at another institution, try reading a shared lesson and replying privately. Confirm the second student cannot open the conversation. Remove a student and check the old join code and material URL again.
3. Invite blind participants to use NVDA or JAWS, VoiceOver, TalkBack and their own Braille devices. Record how easily they find course content, manage audio, send messages, hear errors and recover from connection loss.
4. Review the content of representative courses including complex maths, diagrams, tables, scanned PDFs and Nigerian names. Provide corrected descriptions and alternative accessible formats.
5. Check security controls, privacy handling, mobile data use, peak load and recovery before general release. Record defects, owners and retest outcomes.

Live deployment, real-user screen-reader testing, penetration testing, formal conformance evaluation and production capacity testing are outstanding.


## Release 1.1 checks (18 December 2026)

- 33 Django tests pass on SQLite: the 12 pilot tests, the same 12 re-run with the new limits active, and 9 new tests covering forced password change, operator-issued accounts, revision, lecturer totals, export, hourly limits, text-only messages, audit content and private demonstration classes.
- `bash start.sh demo` was launched in production mode locally. `/health/` and `/` returned 200, other paths redirected to HTTPS, and the sign-in page offered both demonstration roles under a `replit.app` host name.
- A Chrome walkthrough at 1150 and 375 pixels covered sign-in, home, library, reader, question draft recovery, dark theme, records download, text-only reading and messages, privacy notice, lecturer messages, reply, editing and structure check. axe-core with WCAG 2.0, 2.1 and 2.2 A and AA tags reported no violations and no horizontal overflow in the sampled states.
- The standalone demo was rebuilt and its role switch, needs-reply filter and editing were exercised.

Not yet verified: the live Replit deployment, PostgreSQL with release 1.1, screen-reader testing with students, penetration testing and load testing. Hourly limits are counted per server process.

## Release 1.2 checks (19 December 2026)

- 34 Django tests pass, including the single-address rule.
- `deploy/setup.sh` and the production server were run locally from a clean copy. `www.learn.newsoftplc.net` returned 200, `learn.newsoftplc.net` redirected to it, and `learn.newsoftplc.com`, a `replit.app` name and an unknown name each returned 400. `/api/state/` without a session returned 401.
- The Passenger entry point returned 200 for an HTTPS request and redirected a plain HTTP request.

Not verified: the real server, DNS and certificate for `www.learn.newsoftplc.net`, and the cPanel or nginx steps on that server.

## Release 1.3 checks (19 December 2026)

- 36 Django tests pass on SQLite and on PostgreSQL 16, including invitation rules: single use, expiry, cancellation, role and institution taken from the invitation only, lecturers limited to their own courses.
- A Chrome walkthrough covered the whole chain: first-administrator link, administrator invites a lecturer, lecturer creates a course and invites a student, student accepts on a 375 pixel screen and is enrolled, a used link and a cancelled link return 404, and a weak password is refused. axe-core reported no WCAG A or AA violations on the sign-in, invitation and roster screens.
- `deploy/setup.sh` and the production server were rehearsed against PostgreSQL in invitation-only mode: the administrator link printed once, a second run printed none, `/health/` returned 200 and the first page was the sign-in page.
- No telephone number remains in any page, setting or document.

Not verified: `deploy/install.sh` on a real VPS (package installation, PostgreSQL creation, nginx, certificate), and email delivery of invitations.

## Release 1.4 checks (20 December 2026)

- 36 Django tests pass.
- The production server was rehearsed with the single-file database: `/health/` returned 200, plain HTTP and the bare host name redirected to `https://www.learn.newsoftplc.net`, another host name returned 400, the sign-in page showed "invitation only", the administrator link printed once and `manage.py backup` wrote a copy.

Not verified: `deploy/install-bluehost.sh` on a real Bluehost server. Its cPanel steps (account lookup, Apache include files, AutoSSL) and the Apache proxy settings have not been run anywhere.

## Release 2.0 checks (20 December 2026)

- 50 Django tests pass on SQLite and on PostgreSQL 16. The 14 new tests cover: course pages for members only; announcements; recording upload, byte-range streaming, captions, hiding and links; live-class joining, attendance, the private reason for absence and the lecturer-only register; embedded-room security headers; discussions and moderation; assignments, file privacy, marking limits, locked work and private grades; Head of Department invitations singly and in bulk, across departments; sign-in by email; the first administrator's fixed email address; branding and upload limits; the single address.
- A Chrome walkthrough covered 44 page states as administrator, Head of Department, lecturer (desktop) and student (375 pixel phone), in standard, dark, high-contrast and extra-large text settings. axe-core with WCAG 2.0, 2.1 and 2.2 A and AA plus best-practice rules reported no violations, no horizontal overflow and exactly one main heading on every page. Focus moved to the result message or the first error after each form. An uploaded audio recording played with the correct length.
- The production server was rehearsed with the single-file database: `www.learn.newsoftplc.net` returned 200, `learn.newsoftplc.net` redirected to it, `learn.new-soft-group.net` and an unknown name returned 400 (repeated for 2.0.1 after the address change), course and department pages redirected signed-out visitors to sign-in, and the administrator invitation named info.ntt@proton.me.
- kMeet was checked in a browser: it serves a join page for a room name chosen by the app.

Not verified:
- The installers on a real server, including the cPanel subdomain and certificate steps.
- A real live class with several people in the room, and whether kMeet permits the embedded mode (the default opens the room in a new tab).
- Email delivery of invitations.
- Video (as opposed to audio) playback on iPhone, large uploads over a slow connection, and disk use under real load.
- Testing with blind and low-vision students using their own screen readers. Automated checks do not replace this.

## Release 2.1 checks (20 December 2026)

Verified:
- 55 Django tests pass on SQLite and on PostgreSQL 16. The 5 new tests cover: the guide is open to visitors and linked from sign-in; the ten starting collections appear for students, lecturers, Heads of Department and administrators at every institution; search and type filter; a lecturer's book is visible and downloadable only at the lecturer's own institution, needs the free-to-share confirmation and a permitted file type, and can be removed only by the person who added it or an administrator; an administrator's book reaches every institution; institution types.
- The release 2.0 walkthrough of 44 page states was repeated after the menu changes and passed again.
- A Chrome walkthrough covered 19 page states: the guide as a visitor on a 375 pixel phone and on a desktop, Free books as lecturer, student (phone) and Head of Department, the add-book form with and without errors, search with one result and with none, and the guide and Free books in dark, high-contrast and extra-large text settings. axe-core with WCAG 2.0, 2.1 and 2.2 A and AA plus best-practice rules reported no violations, no horizontal overflow, one main heading per page and no skipped heading levels. The skip link is the first keyboard stop and moves focus to the main content. Focus moved to the result or the error after each form. A book file downloaded under its title.

Not verified:
- The guide has not been read through by blind users with TalkBack, VoiceOver, NVDA or JAWS. The key and gesture lists follow those products' standard commands, which can differ between versions.
- The ten collections are run by other organisations. Their addresses were correct when added; how well each site and each book works with a screen reader was not tested, and many of their PDFs may be hard to read.
- Whether each book a lecturer adds is really free to share. The form asks for confirmation; an administrator can remove any entry.

## Release 2.2 checks (20 December 2026)

Verified:
- 57 Django tests pass on SQLite and on PostgreSQL 16. The 2 new tests cover the public website, help index and both manuals being open to visitors with one main heading each, record pages staying behind sign-in, and no Replit or demonstration configuration being shipped.
- A Chrome walkthrough covered 16 page states: the website page, help index, both manuals, the guide and sign-in on a 375 pixel phone and a desktop, plus signed-in, dark, high-contrast and extra-large text states. axe-core reported no violations, no horizontal overflow, one main heading per page, no skipped heading levels and no broken in-page links. All 11 internal links on the public pages answered.
- The production server was rehearsed: the website, help, manuals, guide and sign-in returned 200 at `www.learn.newsoftplc.net`; Free books and Courses redirected visitors to sign-in; the name without `www` redirected; another host name returned 400; the word “demo” does not appear on the website page.
- `deploy/update.sh` was rehearsed on a copy installed at release 2.1: it backed up the database, moved to 2.2, applied settings checks, and on a second run reported nothing to do.
- The manuals and the guide print to tagged PDF from the live pages.

Not verified:
- The GitHub workflows have not run against the real server: the SSH step, the limited key, and the service restart and return-to-previous-code path in `update.sh` need a real server with systemd.
- The manuals have not been read by lecturers or students in the pilot. Button names were checked against the application's pages.

## Release 2.3 checks (20 December 2026): final pilot release

Verified:
- 58 Django tests pass on SQLite and on PostgreSQL 16, and on GitHub Actions. The new test checks that “Powered by Newsoft” is in the footer of the public pages, the signed-in pages for each role, administration, the reader script and the error page.
- All three Chrome walkthroughs were repeated on this release and passed: 44 page states for the four roles, 19 for the guide and Free books, and 16 for the public website, help and manuals. axe-core reported no violations.
- The production server was rehearsed again at `www.learn.newsoftplc.net`.
- `pip-audit` found no known vulnerabilities in the pinned packages. A search of the code found no unescaped output, raw database queries, shell commands built from input, or views exempt from request-forgery protection.

Still not verified, and needed before students are invited:
- The installer, `update.sh` restart path and the GitHub Publish step on the real Bluehost server.
- Use by blind and low-vision students with their own screen readers, including the guide and manuals.
- A real live class with several people; email delivery of invitations; video playback on iPhone; large uploads on slow connections.
- How well the ten outside book collections work with a screen reader.

## Release 2.4 checks (20 December 2026)

Verified:
- 71 Django tests pass on SQLite and on PostgreSQL 16. The 13 new tests cover: the comparison itself; the student's 3-check and 2,500-word limits, that a refused check is not counted, and that a classmate is never named; the lecturer's on and off switch and report; reading of attached documents; a new institution's 365-day year, automatic renewal, pausing with renewal off, the last day, and invitations to a paused institution; the administrator's renewal action; the 90-day list in administration and the single email to info.ntt@proton.me; the public Offline page and service worker holding no personal data; save buttons and access to reading data.
- A Chrome walkthrough covered 16 new page states with no automated accessibility violations. In it a student checked an answer on a phone and saw the matches without the classmate's name; the lecturer opened the report and switched the student check off; a paused institution's student saw Access paused; and, with the real content security policy, a recording and a reading were saved, the browser was taken offline, the Offline page opened in place of a course page, the reading displayed and the recording played at its correct length. A copy whose saved date was moved back 366 days was removed on the next visit.
- The three earlier walkthroughs (44, 19 and 16 page states) were repeated and passed.

Not verified:
- Offline copies on a real Android phone and a real iPhone. Browsers may clear a site's stored data when the device is short of space, and Safari may clear it for a site that is not installed to the home screen and has not been used for some days. Large videos were not tried.
- The similarity check on real coursework. It compares exact wording in runs of five words, so paraphrased or translated copying is not found, and it knows nothing outside Learn App.
- The daily renewal email from the real server, which needs the mail settings.

## Release 2.5 checks (20 December 2026)

Verified:
- 79 Django tests pass on SQLite and on PostgreSQL 16. The 8 new tests cover: an invitation needing name, email and registration number, and refusing a number or email already in use; the student having to type the matching number; the account waiting for activation; activation and deactivation by the lecturer and by the Head of Department, and by nobody else; the class register and its CSV; sign-in with the registration number, and the same number at two institutions; the number on attendance, grades, marking and similarity pages; a stranger seeing only the sign-in form, with every other page redirecting; an invitation link opening the guide and manuals in that browser only; signing out hiding them again.
- The main Chrome walkthrough now covers 53 page states, including a wrong registration number, the waiting page, the class register for the lecturer and for the Head of Department, and activation. The other walkthroughs (19, 17 and 16 page states) were repeated. No automated accessibility violations.
- In the browser a stranger's page showed the sign-in form and no description, enquiry address or manual links, and the guide, help and manual addresses redirected to sign-in.

Not verified:
- Hiding depends on search engines honouring the no-index instruction; a site already listed can take time to disappear. The sign-in address stays reachable so that invited people can sign in.
- The registration-number and activation steps with real class lists and real students, including blind students.

## Release 2.6 checks (20 December 2026)

Verified:
- 86 Django tests pass on SQLite and on PostgreSQL 16. The 7 new tests cover: password reset from request to sign-in with the new password, by email address and by registration number; the same answer for an unknown address; a link working once and expiring; three requests an hour for an address; no link for a deactivated account; a locked-out person signing in after a reset; the page saying so when no mail server is set; pages and data being compressed while recordings are not; versioned styles and scripts; and each manual and the guide downloading as PDF and as one self-contained web page, for invited and signed-in people only.
- In Chrome the reset pages (7 states) had no automated accessibility violations, and a form submitted three times in a row sent one request and created one record.
- All other walkthroughs were repeated: 53, 19, 17 and 16 page states, no violations.
- Slow connections, measured in Chrome against the live-mode server with a phone-sized screen and nothing kept by the browser:

  | Connection | First visit, readable | First visit, complete | Later pages |
  |---|---|---|---|
  | 2G: 250 kbit/s down, 300 ms delay | 1.1 to 1.2 s (Home 2.5 s) | 2.6 to 3.1 s | 0.4 to 1.2 s |
  | Very slow: 50 kbit/s down, 500 ms delay | 3.6 to 4.1 s (Home 8.8 s) | 10 to 14 s | 1.0 to 1.8 s |

  A first visit transferred 50 to 55 KB (Home 72 KB), of which the typeface is 37 KB and arrives after the text is readable. Later pages transferred 2 to 4 KB.
- `pip-audit` found no known vulnerabilities in the pinned packages.

Not verified:
- Delivery of the reset email from the real server, and how long it takes to arrive. It needs the mail settings.
- Speed on real Nigerian mobile networks, which also depends on the distance to the server and on packet loss. The measurements above are simulated, and exclude recordings, live classes and uploads, which need far more data than pages.

## Release 2.7 checks (20 December 2026)

Verified:
- 89 Django tests pass on SQLite and on PostgreSQL 16. The 3 new tests follow the whole chain: an institution administrator invited from the server adds a faculty and invites a Dean; the Dean adds a department and invites its Head; the Head invites a lecturer and uploads a student list with good and bad lines; a listed student registers and is active at once; the lecturer adds students from the list by level; a listed student who registers afterwards is in the course at once. They also cover: each managing role reaching only its own page; a new link for a listed student replacing the old one and keeping chosen courses; a registration number refused when it is on a list with another email address or in another department; a lecturer of another department not seeing or adding this department's students; the new manual and its downloads.
- In Chrome, on a phone-sized screen and at 1280 pixels wide, the Institution, Faculty and Department pages, the student list, the class register with the department list, the student's course list, the new manual and Help passed 28 page states with no automated accessibility violations, no sideways scrolling and no script errors. Students were ticked and added with the keyboard alone, and after each action the keyboard focus was on the result or the error.
- The four manual PDFs were printed again from the pages.

Not verified:
- The earlier walkthroughs (112 page states at release 2.6) were not repeated for this release. A change to table layout in this release applies to them too.
- The chain with real institutions, real class lists exported from a registry system, and lists larger than the 300-a-time limit.
- Email delivery of the links. Without mail settings each link must be copied and sent by hand, which is slow for a large student list.
- `https://www.learn.newsoftplc.net` did not open when last checked on 20 December 2026.
