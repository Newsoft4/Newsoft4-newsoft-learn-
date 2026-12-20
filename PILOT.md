# Starting the pilot

A checklist for taking Learn App from installed to in use by real institutions. Tick each line before inviting students.

## 1. Server

- [ ] `deploy/install-bluehost.sh` has run on the Bluehost server without warnings.
- [ ] The five checks in `DEPLOY.md` (“After it is live”) pass from a computer outside the server.
- [ ] The HTTPS certificate is valid for `www.learn.newsoftplc.net` and `learn.newsoftplc.net`.
- [ ] A copy of `/srv/newsoft-learn/data` is taken off the server on a schedule, and one restore has been tested.
- [ ] Free disk space is watched. Recordings and books are the large items.
- [ ] Mail settings are in `.env`, a test invitation arrived by email, and a test password reset arrived and worked. Without mail settings, forgotten passwords are reset by an administrator.
- [ ] GitHub publishing secrets are set and one test publish has succeeded (optional but recommended).

## 2. Administration

- [ ] The first administrator link was opened by the Chairman at info.ntt@proton.me and the account created.
- [ ] A second administrator has been invited, so that access does not depend on one person.
- [ ] Each pilot institution is added with its correct type, and its departments are added.
- [ ] The institution administrator has received an invitation, signed in and added the faculties.
- [ ] Each Dean has signed in and added the departments.
- [ ] Each Head of Department has signed in, invited the lecturers and uploaded the student list with registration numbers and levels.
- [ ] Each lecturer has added students to each course from the department list.
- [ ] Each institution's subscription year and automatic renewal are set as agreed with it, and the 90-day renewal notice has been seen on the administration front page.
- [ ] Mail settings are in place if the renewal notice should reach info.ntt@proton.me by email.

## 3. Trial with blind and low-vision users

This is the step that decides whether the pilot serves the people it is for. Automated checks cannot replace it.

- [ ] At least three blind or low-vision students have completed these tasks on their own phones or computers, with their own screen readers: accept an invitation, sign in, open a reading, use read-aloud, ask the lecturer a question, join a live class, send a reason for absence, hand in an assignment by voice or braille file, read a mark, and open a free book.
- [ ] Android with TalkBack, iPhone with VoiceOver, and Windows with NVDA or JAWS were each used by at least one person.
- [ ] They have read the guide at `/guide/` and said whether it is correct for their devices.
- [ ] Every difficulty they reported is recorded, and the serious ones are fixed before wider invitations.
- [ ] One real live class with a lecturer and several students has been held.
- [ ] A recording and a reading have been saved for offline use on an Android phone and an iPhone, and opened with mobile data and Wi-Fi switched off.
- [ ] A blind student has used Check similarity with a screen reader and understood the result.

## 4. Lecturers

- [ ] Each lecturer has read `/manual/lecturers/`, especially section 4 (publish text, not scans) and section 15.
- [ ] Each course has at least one reading with headings, checked with Check structure.
- [ ] Lecturers have each class list with registration numbers and email addresses, and know to check the number before selecting Activate.
- [ ] Lecturers know that only free-to-share books go into Free books.
- [ ] Lecturers know that the similarity report compares work inside Learn App only, and that a high figure is a reason to read closely, not proof.

## 5. Data protection (Nigeria Data Protection Act 2023)

- [ ] Each institution has agreed in writing who is responsible for students' records, what Learn App may be used for, and how long records are kept.
- [ ] The privacy notice at `/privacy/` has been read by each institution and matches that agreement.
- [ ] Students are told about the privacy notice when invited.
- [ ] The retention period is set and `python manage.py purge` is scheduled or run to it.
- [ ] There is a named person and a procedure for a data breach, and for a student's request to see, correct or delete records.
- [ ] Access to the server and to administration is limited to named people.

## 6. Support

- [ ] Someone reads enquiry@new-soft-group.net every working day during the pilot.
- [ ] Students know to ask their lecturer first; lecturers know to ask their Head of Department.
- [ ] There is a simple record of problems and what was done.

## 7. After four weeks

- [ ] Review with the institutions: what students used, what was hard, what was missing.
- [ ] Decide what to change before more institutions join.
