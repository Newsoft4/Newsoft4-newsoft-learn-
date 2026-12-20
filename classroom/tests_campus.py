import io
from datetime import timedelta

from django.core import mail
from django.core.cache import cache
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.test import Client, TestCase, override_settings
from django.utils import timezone

from .models import (
    Announcement,
    Assignment,
    Attendance,
    Course,
    Department,
    Institution,
    Invitation,
    LiveClass,
    Person,
    Post,
    Submission,
    Topic,
    Video,
)

import tempfile

MEDIA = tempfile.mkdtemp(prefix="learn-test-media-")



def invited():
    """A browser in which a valid invitation link has been opened."""
    client = Client()
    session = client.session
    session["invited"] = True
    session.save()
    return client

@override_settings(MEDIA_ROOT=MEDIA)
class CampusTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.uni = Institution.objects.create(name="School A")
        cls.dept = Department.objects.create(institution=cls.uni, name="Politics")
        cls.other_dept = Department.objects.create(institution=cls.uni, name="Law")

        def person(name, role="student", **more):
            return Person.objects.create_user(
                username=name,
                email=name + "@example.com",
                password="a private sentence 4 me",
                role=role,
                institution=cls.uni,
                first_name=name.title(),
                last_name="Test",
                **more,
            )

        cls.hod = person("head", "hod", department=cls.dept)
        cls.t = person("lecturer", "lecturer", department=cls.dept)
        cls.t2 = person("lecturer2", "lecturer", department=cls.other_dept)
        cls.student = person("student")
        cls.peer = person("peer")
        cls.outsider = person("outsider")
        cls.c = Course.objects.create(
            institution=cls.uni,
            department=cls.dept,
            lecturer=cls.t,
            code="POL 101",
            title="Politics",
        )
        cls.c.students.add(cls.student, cls.peer)
        cls.base = "/c/%d/" % cls.c.pk

    def setUp(self):
        cache.clear()

    def as_(self, person):
        client = Client()
        client.force_login(person)
        return client

    def soon(self, minutes=5):
        when = timezone.localtime(timezone.now() + timedelta(minutes=minutes))
        return {"date": when.strftime("%Y-%m-%d"), "time": when.strftime("%H:%M")}

    # -- who can reach a course

    def test_course_pages_are_for_members_only(self):
        paths = [
            "",
            "readings/",
            "videos/",
            "live/",
            "discussions/",
            "assignments/",
            "grades/",
        ]
        for person in (self.student, self.t):
            client = self.as_(person)
            for path in paths:
                self.assertEqual(client.get(self.base + path).status_code, 200, path)
        for person in (self.outsider, self.t2):
            client = self.as_(person)
            for path in paths:
                self.assertEqual(client.get(self.base + path).status_code, 404, path)
        self.assertEqual(Client().get(self.base).status_code, 302)
        # The Head of Department is sent to the department page, not into courses.
        self.assertRedirects(
            self.as_(self.hod).get(self.base),
            "/department/",
            fetch_redirect_response=False,
        )
        for path in (
            "announcements/new/",
            "videos/new/",
            "live/new/",
            "assignments/new/",
        ):
            self.assertEqual(
                self.as_(self.student).get(self.base + path).status_code, 404
            )
            self.assertEqual(self.as_(self.t).get(self.base + path).status_code, 200)

    def test_announcements(self):
        t = self.as_(self.t)
        r = t.post(
            self.base + "announcements/new/",
            {"title": "Welcome", "body": "Read <b>chapter 1</b>."},
        )
        self.assertRedirects(r, self.base)
        page = self.as_(self.student).get(self.base)
        self.assertContains(page, "Read &lt;b&gt;chapter 1&lt;/b&gt;.")
        self.assertNotContains(page, "Remove<span")
        item = Announcement.objects.get()
        gone = self.base + "announcements/%d/remove/" % item.pk
        self.assertEqual(self.as_(self.student).post(gone).status_code, 404)
        t.post(gone)
        self.assertFalse(Announcement.objects.exists())

    # -- recordings

    def test_recording_upload_stream_and_transcript(self):
        t = self.as_(self.t)
        data = bytes(range(256)) * 40
        no_text = t.post(
            self.base + "videos/new/",
            {
                "title": "Week 1",
                "file": SimpleUploadedFile("week1.mp4", data, "video/mp4"),
            },
        )
        self.assertEqual(no_text.status_code, 200)
        self.assertFalse(Video.objects.exists())
        bad = t.post(
            self.base + "videos/new/",
            {
                "title": "Bad",
                "transcript": "x",
                "file": SimpleUploadedFile("a.exe", b"MZ"),
            },
        )
        self.assertContains(bad, "Use an MP4")
        both = t.post(
            self.base + "videos/new/",
            {
                "title": "Both",
                "transcript": "x",
                "link": "https://example.com/v",
                "file": SimpleUploadedFile("a.mp4", b"1234"),
            },
        )
        self.assertContains(both, "either a recording file or a link")
        r = t.post(
            self.base + "videos/new/",
            {
                "title": "Week 1",
                "transcript": "The lecturer greets the class.",
                "file": SimpleUploadedFile("week1.mp4", data, "video/mp4"),
                "captions": SimpleUploadedFile(
                    "week1.vtt", b"WEBVTT\n\n00:00.000 --> 00:02.000\nHello"
                ),
            },
        )
        self.assertEqual(r.status_code, 302, r.content.decode()[-2500:])
        v = Video.objects.get()
        self.assertRedirects(r, self.base + "videos/%d/" % v.pk)
        self.assertNotIn("week1", v.file.name)
        s = self.as_(self.student)
        page = s.get(self.base + "videos/%d/" % v.pk)
        self.assertContains(page, "The lecturer greets the class.")
        self.assertContains(page, "<track")
        whole = s.get(self.base + "videos/%d/file/" % v.pk)
        self.assertEqual(b"".join(whole.streaming_content), data)
        self.assertEqual(whole["Content-Type"], "video/mp4")
        part = s.get(self.base + "videos/%d/file/" % v.pk, HTTP_RANGE="bytes=10-19")
        self.assertEqual(part.status_code, 206)
        self.assertEqual(b"".join(part.streaming_content), data[10:20])
        self.assertEqual(part["Content-Range"], "bytes 10-19/%d" % len(data))
        tail = s.get(self.base + "videos/%d/file/" % v.pk, HTTP_RANGE="bytes=-5")
        self.assertEqual(b"".join(tail.streaming_content), data[-5:])
        beyond = s.get(self.base + "videos/%d/file/" % v.pk, HTTP_RANGE="bytes=999999-")
        self.assertEqual(beyond.status_code, 416)
        self.assertEqual(
            s.get(self.base + "videos/%d/captions/" % v.pk)["Content-Type"], "text/vtt"
        )
        self.assertEqual(
            self.as_(self.outsider)
            .get(self.base + "videos/%d/file/" % v.pk)
            .status_code,
            404,
        )
        self.assertEqual(
            Client().get(self.base + "videos/%d/file/" % v.pk).status_code, 302
        )
        # Hidden recordings disappear for students, file included.
        self.assertEqual(s.post(self.base + "videos/%d/" % v.pk).status_code, 404)
        t.post(self.base + "videos/%d/" % v.pk)
        self.assertEqual(s.get(self.base + "videos/%d/" % v.pk).status_code, 404)
        self.assertEqual(s.get(self.base + "videos/%d/file/" % v.pk).status_code, 404)
        self.assertEqual(t.get(self.base + "videos/%d/file/" % v.pk).status_code, 200)

    def test_recording_by_link(self):
        t = self.as_(self.t)
        r = t.post(
            self.base + "videos/new/",
            {
                "title": "Talk",
                "transcript": "Summary.",
                "link": "https://example.org/talk",
            },
        )
        v = Video.objects.get()
        self.assertRedirects(r, self.base + "videos/%d/" % v.pk)
        page = self.as_(self.student).get(self.base + "videos/%d/" % v.pk)
        self.assertContains(page, 'href="https://example.org/talk"')
        self.assertContains(page, "opens in a new tab")
        self.assertEqual(
            self.as_(self.student)
            .get(self.base + "videos/%d/file/" % v.pk)
            .status_code,
            404,
        )

    # -- live classes, attendance and private reasons

    def test_live_class_attendance_and_private_reason(self):
        t, s, p = self.as_(self.t), self.as_(self.student), self.as_(self.peer)
        past = t.post(
            self.base + "live/new/",
            {"title": "Old", "date": "2020-01-01", "time": "09:00", "minutes": "60"},
        )
        self.assertContains(past, "has not passed")
        r = t.post(
            self.base + "live/new/",
            {
                "title": "Week 2 live",
                "minutes": "60",
                "notes": "Bring questions.",
                **self.soon(),
            },
        )
        live = LiveClass.objects.get()
        here = self.base + "live/%d/" % live.pk
        self.assertRedirects(r, here)
        self.assertTrue(live.room.startswith("learn-") and len(live.room) > 20)
        self.assertEqual(live.state, "open")
        # A student cannot enter the room page before joining.
        self.assertRedirects(s.get(here + "room/"), here)
        joined = s.post(here, {"do": "join"})
        self.assertRedirects(joined, here + "room/")
        room = s.get(here + "room/")
        self.assertContains(room, "You are marked present")
        self.assertContains(room, "https://kmeet.infomaniak.com/" + live.room)
        self.assertContains(room, "startWithAudioMuted")
        self.assertNotContains(room, "<iframe")
        self.assertTrue(Attendance.objects.get(student=self.student).present)
        # The peer is absent and gives a reason that only the lecturer may read.
        p.post(here, {"do": "reason", "reason": "Hospital appointment"})
        self.assertContains(p.get(here), "Hospital appointment")
        self.assertNotContains(s.get(here), "Hospital appointment")
        self.assertNotContains(s.get(self.base + "live/"), "Hospital appointment")
        register = t.get(here)
        self.assertContains(register, "Hospital appointment")
        self.assertContains(register, "1 of 2 students present")
        sheet = t.get(here + "?format=csv")
        self.assertEqual(sheet["Content-Type"], "text/csv; charset=utf-8")
        self.assertIn("Hospital appointment", sheet.content.decode())
        self.assertEqual(
            s.get(here + "?format=csv")["Content-Type"].split(";")[0], "text/html"
        )
        # Outsiders and the Head of Department never see it.
        self.assertEqual(self.as_(self.outsider).get(here).status_code, 404)
        self.assertEqual(
            self.as_(self.outsider).post(here, {"do": "join"}).status_code, 404
        )
        self.assertNotContains(
            self.as_(self.hod).get("/department/"), "Hospital appointment"
        )
        # Students cannot change the register; the lecturer can.
        s.post(here, {"do": "present", "student": self.peer.pk})
        self.assertFalse(Attendance.objects.get(student=self.peer).present)
        t.post(here, {"do": "present", "student": self.peer.pk})
        self.assertTrue(Attendance.objects.get(student=self.peer).present)
        self.assertEqual(
            Attendance.objects.get(student=self.peer).reason, "Hospital appointment"
        )
        self.assertEqual(
            t.post(here, {"do": "present", "student": self.outsider.pk}).status_code,
            404,
        )
        # Cancelled classes cannot be joined.
        t.post(here, {"do": "cancel"})
        self.assertRedirects(p.post(here, {"do": "join"}), here)
        self.assertEqual(p.get(here + "room/").status_code, 404)

    def test_live_class_not_open_yet_and_other_link(self):
        t, s = self.as_(self.t), self.as_(self.student)
        t.post(
            self.base + "live/new/",
            {
                "title": "Later",
                "minutes": "45",
                "link": "https://zoom.example/j/1",
                **self.soon(600),
            },
        )
        live = LiveClass.objects.get()
        here = self.base + "live/%d/" % live.pk
        self.assertContains(s.get(here), "opens 15 minutes before")
        self.assertRedirects(s.post(here, {"do": "join"}), here)
        self.assertFalse(Attendance.objects.exists())
        # The lecturer may open the room early, and the other link is used as given.
        self.assertRedirects(t.post(here, {"do": "join"}), here + "room/")
        self.assertContains(t.get(here + "room/"), 'href="https://zoom.example/j/1"')

    @override_settings(LIVE_EMBED=True, LIVE_SERVER="meet.example.org")
    def test_embedded_room_headers(self):
        t = self.as_(self.t)
        t.post(
            self.base + "live/new/", {"title": "In app", "minutes": "30", **self.soon()}
        )
        live = LiveClass.objects.get()
        t.post(self.base + "live/%d/" % live.pk, {"do": "join"})
        room = t.get(self.base + "live/%d/room/" % live.pk)
        self.assertContains(room, "<iframe")
        self.assertIn(
            "frame-src https://meet.example.org", room["Content-Security-Policy"]
        )
        self.assertIn(
            'microphone=(self "https://meet.example.org")', room["Permissions-Policy"]
        )
        elsewhere = t.get(self.base)
        self.assertNotIn("frame-src", elsewhere["Content-Security-Policy"])
        self.assertIn("microphone=()", elsewhere["Permissions-Policy"])

    # -- discussions

    def test_discussions(self):
        s, p, t = self.as_(self.student), self.as_(self.peer), self.as_(self.t)
        r = s.post(
            self.base + "discussions/", {"title": "Exam date?", "body": "When is it?"}
        )
        topic = Topic.objects.get()
        here = self.base + "discussions/%d/" % topic.pk
        self.assertRedirects(r, here)
        p.post(here, {"do": "reply", "body": "I think <i>May</i>."})
        t.post(here, {"do": "reply", "body": "It is on 4 May."})
        page = s.get(here)
        self.assertContains(page, "I think &lt;i&gt;May&lt;/i&gt;.")
        self.assertContains(page, "2 replies")
        self.assertContains(page, "Lecturer</span>")
        self.assertEqual(self.as_(self.outsider).get(here).status_code, 404)
        self.assertEqual(
            self.as_(self.outsider)
            .post(here, {"do": "reply", "body": "x"})
            .status_code,
            404,
        )
        # Only the lecturer moderates.
        first = Post.objects.order_by("id").first()
        for action in ("pin", "close", "remove", "delete"):
            self.assertEqual(
                s.post(here, {"do": action, "post": first.pk}).status_code, 404
            )
        t.post(here, {"do": "remove", "post": first.pk})
        self.assertNotContains(s.get(here), "I think")
        self.assertContains(s.get(here), "A reply was removed by the lecturer")
        t.post(here, {"do": "close"})
        s.post(here, {"do": "reply", "body": "Too late"})
        self.assertEqual(Post.objects.count(), 2)
        t.post(here, {"do": "delete"})
        self.assertFalse(Topic.objects.exists())

    # -- assignments and grades

    def test_assignments_and_private_grades(self):
        t, s, p = self.as_(self.t), self.as_(self.student), self.as_(self.peer)
        r = t.post(
            self.base + "assignments/new/",
            {
                "title": "Essay 1",
                "instructions": "Write 500 words.",
                "points": "50",
                **self.soon(60),
            },
        )
        work = Assignment.objects.get()
        here = self.base + "assignments/%d/" % work.pk
        self.assertRedirects(r, here)
        self.assertContains(
            s.post(here, {"text": "  "}), "Write an answer or attach a file"
        )
        self.assertContains(
            s.post(here, {"file": SimpleUploadedFile("run.exe", b"MZ")}),
            "This kind of file is not accepted",
        )
        s.post(
            here,
            {
                "text": "My essay text",
                "file": SimpleUploadedFile("essay one.docx", b"PK-docx"),
            },
        )
        p.post(here, {"text": "Peer essay"})
        mine = Submission.objects.get(student=self.student)
        theirs = Submission.objects.get(student=self.peer)
        self.assertFalse(mine.late)
        self.assertNotIn("essay", mine.file.name)
        # Each student sees and downloads only their own work.
        self.assertNotContains(s.get(here), "Peer essay")
        got = s.get(self.base + "work/%d/" % mine.pk)
        self.assertEqual(b"".join(got.streaming_content), b"PK-docx")
        self.assertIn("attachment", got["Content-Disposition"])
        self.assertEqual(p.get(self.base + "work/%d/" % mine.pk).status_code, 404)
        self.assertEqual(
            self.as_(self.outsider).get(self.base + "work/%d/" % mine.pk).status_code,
            404,
        )
        self.assertEqual(t.get(self.base + "work/%d/" % mine.pk).status_code, 200)
        # A student cannot mark, and a mark cannot exceed the marks available.
        s.post(
            here,
            {
                "submission": mine.pk,
                "s%d-grade" % mine.pk: "50",
                "text": "My essay text",
            },
        )
        mine.refresh_from_db()
        self.assertIsNone(mine.grade)
        over = t.post(here, {"submission": mine.pk, "s%d-grade" % mine.pk: "60"})
        self.assertEqual(over.status_code, 400)
        self.assertContains(over, "cannot be more than 50", status_code=400)
        t.post(
            here,
            {
                "submission": mine.pk,
                "s%d-grade" % mine.pk: "41.5",
                "s%d-feedback" % mine.pk: "Clear argument.",
            },
        )
        marked = s.get(here)
        self.assertContains(marked, "41.5 out of 50")
        self.assertContains(marked, "Clear argument.")
        # Marked work is locked.
        s.post(here, {"text": "Changed after marking"})
        mine.refresh_from_db()
        self.assertEqual(mine.text, "My essay text")
        grades = s.get(self.base + "grades/")
        self.assertContains(grades, "Total so far: 41.5 out of 50")
        self.assertNotContains(p.get(self.base + "grades/"), "41.5")
        book = t.get(self.base + "grades/")
        self.assertContains(book, "41.5")
        self.assertContains(book, "To mark")
        sheet = t.get(self.base + "grades/?format=csv").content.decode()
        self.assertIn("Student Test,,student,41.5,41.5", sheet)
        self.assertEqual(
            s.get(self.base + "grades/?format=csv")["Content-Type"].split(";")[0],
            "text/html",
        )
        self.assertEqual(
            t.post(here, {"submission": 99999, "s1-grade": "1"}).status_code, 404
        )
        self.assertTrue(theirs.grade is None)

    # -- Head of Department

    def test_head_of_department_invites_one_and_many(self):
        h = self.as_(self.hod)
        self.assertRedirects(h.get("/"), "/department/", fetch_redirect_response=False)
        for person in (self.t, self.student):
            self.assertEqual(self.as_(person).get("/department/").status_code, 404)
        page = h.get("/department/")
        self.assertContains(page, "Politics")
        self.assertContains(page, "POL 101: Politics")
        self.assertContains(page, "lecturer@example.com")
        self.assertNotContains(page, "lecturer2@example.com")
        made = h.post(
            "/department/",
            {"do": "one", "one-name": "Dr Ada Obi", "one-email": "ada@example.com"},
        )
        self.assertContains(made, "1 invitation created")
        link = made.context["made"][0][1]
        twice = h.post(
            "/department/",
            {"do": "one", "one-name": "Dr Ada Obi", "one-email": "ADA@example.com"},
        )
        self.assertContains(twice, "already has a waiting invitation", status_code=400)
        listed = (
            "Full name, Email\n"
            "Dr Bala Musa, bala@example.com\n"
            "Prof Chi Eze; chi@example.com\n"
            "No Email Person\n"
            "Dr Bala Again, bala@example.com\n"
            "Existing Lecturer, lecturer@example.com\n"
            ", nameless@example.com\n"
        )
        bulk = h.post(
            "/department/",
            {
                "do": "many",
                "many-people": "Dr Dan Yaro, dan@example.com",
                "many-file": SimpleUploadedFile("staff.csv", listed.encode()),
            },
        )
        self.assertContains(bulk, "3 invitations created")
        self.assertContains(bulk, "4 lines skipped")
        for why in (
            "no valid email address",
            "listed twice",
            "already has an account",
            "no name",
        ):
            self.assertContains(bulk, why)
        self.assertEqual(
            Invitation.objects.filter(role="lecturer", department=self.dept).count(), 4
        )
        # The link makes a lecturer in this department, who can then create a course in it.
        token = link.rstrip("/").rsplit("/", 1)[-1]
        new = Client()
        self.assertContains(new.get("/invite/%s/" % token), "ada@example.com")
        new.post(
            "/invite/%s/" % token,
            {
                "first_name": "Ada",
                "last_name": "Obi",
                "email": "ada@example.com",
                "username": "ada",
                "password1": "a private sentence 4 ada",
                "password2": "a private sentence 4 ada",
            },
        )
        ada = Person.objects.get(username="ada")
        self.assertEqual(
            (ada.role, ada.department, ada.institution),
            ("lecturer", self.dept, self.uni),
        )
        new.post(
            "/api/create/",
            {"code": "POL 202", "title": "Theory"},
            content_type="application/json",
        )
        self.assertEqual(Course.objects.get(code="POL 202").department, self.dept)
        # Cancel a waiting invitation; another department's head cannot.
        waiting = Invitation.objects.filter(used_at=None, department=self.dept).first()
        other_head = Person.objects.create_user(
            username="lawhead",
            role="hod",
            institution=self.uni,
            department=self.other_dept,
        )
        self.as_(other_head).post(
            "/department/", {"do": "cancel", "invitation": waiting.pk}
        )
        waiting.refresh_from_db()
        self.assertFalse(waiting.revoked)
        h.post("/department/", {"do": "cancel", "invitation": waiting.pk})
        waiting.refresh_from_db()
        self.assertTrue(waiting.revoked)

    def test_head_of_department_invitation_and_email_sign_in(self):
        invite, token = Invitation.issue(
            role="hod",
            institution=self.uni,
            department=self.other_dept,
            email="dean@example.com",
        )
        c = Client()
        c.post(
            "/invite/%s/" % token,
            {
                "first_name": "Dean",
                "last_name": "Law",
                "email": "someone-else@example.com",
                "username": "dean",
                "password1": "a private sentence 4 dean",
                "password2": "a private sentence 4 dean",
            },
        )
        dean = Person.objects.get(username="dean")
        # The address on the invitation is kept; it cannot be swapped at sign-up.
        self.assertEqual(
            (dean.role, dean.department, dean.email),
            ("hod", self.other_dept, "dean@example.com"),
        )

        def sign_in(name, password):
            return (
                Client()
                .post("/login/", {"username": name, "password": password})
                .status_code
            )

        self.assertEqual(sign_in("dean@example.com", "wrong password here"), 200)
        self.assertEqual(sign_in("DEAN@example.com", "a private sentence 4 dean"), 302)
        self.assertEqual(sign_in("dean", "a private sentence 4 dean"), 302)
        self.assertEqual(
            sign_in("nobody@example.com", "a private sentence 4 dean"), 200
        )
        # Two accounts cannot share an address.
        _, again = Invitation.issue(role="student", institution=self.uni)
        r = Client().post(
            "/invite/%s/" % again,
            {
                "first_name": "A",
                "last_name": "B",
                "email": "dean@example.com",
                "username": "copy",
                "password1": "a private sentence 4 copy",
                "password2": "a private sentence 4 copy",
            },
        )
        self.assertContains(r, "already exists")

    def test_first_administrator_is_the_named_address(self):
        out = io.StringIO()
        with override_settings(EMAIL_HOST="smtp.example.com"):
            call_command("invite", role="admin", first_admin=True, stdout=out)
        self.assertIn("info.ntt@proton.me", out.getvalue())
        self.assertEqual(mail.outbox[0].to, ["info.ntt@proton.me"])
        self.assertIn("Learn App", mail.outbox[0].subject)
        token = out.getvalue().split("/invite/")[1].split("/")[0]
        c = Client()
        c.post(
            "/invite/%s/" % token,
            {
                "first_name": "Site",
                "last_name": "Owner",
                "email": "attacker@example.com",
                "username": "owner",
                "password1": "a private sentence 4 owner",
                "password2": "a private sentence 4 owner",
            },
        )
        owner = Person.objects.get(username="owner")
        self.assertTrue(owner.is_superuser)
        self.assertEqual(owner.email, "info.ntt@proton.me")
        # An administrator invites another administrator from administration.
        c.post(
            "/admin/classroom/invitation/add/",
            {
                "role": "admin",
                "name": "Second",
                "email": "second@example.com",
                "_save": "Save",
            },
        )
        self.assertTrue(
            Invitation.objects.filter(role="admin", email="second@example.com").exists()
        )
        # ... and a Head of Department needs a department.
        c.post(
            "/admin/classroom/invitation/add/",
            {
                "role": "hod",
                "institution": self.uni.pk,
                "name": "No dept",
                "_save": "Save",
            },
        )
        self.assertFalse(Invitation.objects.filter(name="No dept").exists())

    def test_public_pages_brand_and_upload_limits(self):
        c = invited()
        home = c.get("/")
        self.assertContains(home, "Learn App")
        self.assertContains(home, "Powered by Newsoft")
        self.assertContains(home, "enquiry@new-soft-group.net")
        self.assertContains(c.get("/install/"), "Add to Home Screen")
        self.assertEqual(c.get("/display/").status_code, 302)
        self.assertContains(self.as_(self.student).get("/display/"), "High contrast")
        self.assertContains(
            self.as_(self.student).get("/courses/"), "POL 101: Politics"
        )
        t = self.as_(self.t)
        big = t.post(
            self.base + "discussions/", data=b"x" * 6000000, content_type="text/plain"
        )
        self.assertEqual(big.status_code, 413)

    @override_settings(
        LIVE=True,
        SITE_HOST="www.learn.newsoftplc.net",
        SITE_ALIAS="learn.newsoftplc.net",
        ALLOWED_HOSTS=["www.learn.newsoftplc.net", "learn.newsoftplc.net"],
    )
    def test_one_address(self):
        ok = Client().get("/login/", HTTP_HOST="www.learn.newsoftplc.net")
        self.assertEqual(ok.status_code, 200)
        moved = Client().get("/install/", HTTP_HOST="learn.newsoftplc.net")
        self.assertEqual(moved.status_code, 301)
        self.assertEqual(moved["Location"], "https://www.learn.newsoftplc.net/install/")
        self.assertEqual(
            Client().get("/privacy/", HTTP_HOST="learn.new-soft-group.net").status_code,
            400,
        )


@override_settings(MEDIA_ROOT=MEDIA)
class GuideAndBooksTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.poly = Institution.objects.create(name="Poly A", kind="polytechnic")
        cls.other = Institution.objects.create(name="College B", kind="education")

        def person(name, role, school):
            return Person.objects.create_user(
                username=name,
                email=name + "@example.com",
                password="a private sentence 4 me",
                role=role,
                institution=school,
            )

        cls.t = person("ada", "lecturer", cls.poly)
        cls.student = person("bola", "student", cls.poly)
        cls.hod = person("chidi", "hod", cls.poly)
        cls.far = person("dayo", "student", cls.other)
        cls.owner = Person.objects.create_superuser("root", "r@example.com", "x" * 20)

    def setUp(self):
        cache.clear()

    def as_(self, person):
        client = Client()
        client.force_login(person)
        return client

    def book(self, **changes):
        data = {
            "title": "Notes on Soil",
            "kind": "book",
            "about": "Lecture notes on soil science.",
            "licence": "My own work",
            "confirm": "on",
            "file": SimpleUploadedFile("soil.epub", b"EPUB" * 50),
        }
        data.update(changes)
        return {k: v for k, v in data.items() if v is not None}

    def test_guide_is_open_to_invited_people_and_structured(self):
        self.assertEqual(Client().get("/guide/").status_code, 302)
        page = invited().get("/guide/")
        self.assertEqual(page.status_code, 200)
        html = page.content.decode()
        self.assertEqual(html.count("<h1"), 1)
        for words in ("TalkBack", "VoiceOver", "NVDA", "Skip to main content",
                      "Cannot attend?", "braille file", "For lecturers"):
            self.assertIn(words, html)
        self.assertIn('href="/guide/"', invited().get("/login/").content.decode())
        self.assertNotIn('href="/guide/"', Client().get("/login/").content.decode())

    def test_ten_free_collections_for_every_institution(self):
        from .models import Resource

        self.assertEqual(Resource.objects.filter(institution=None).count(), 10)
        self.assertEqual(Client().get("/books/").status_code, 302)
        for person in (self.student, self.t, self.hod, self.far, self.owner):
            html = self.as_(person).get("/books/").content.decode()
            self.assertIn("OpenStax", html)
            self.assertIn("NOUN e-Courseware", html)
            self.assertIn("(opens in a new tab)", html)
            self.assertEqual(html.count("<h1"), 1)
        found = self.as_(self.student).get("/books/?q=audiobooks").content.decode()
        self.assertIn("LibriVox", found)
        self.assertNotIn("OpenStax", found)
        only = self.as_(self.student).get("/books/?kind=journals").content.decode()
        self.assertIn("African Journals Online", only)
        self.assertNotIn("Wikibooks", only)

    def test_lecturer_adds_a_book_for_own_institution(self):
        from .models import Resource

        self.assertEqual(self.as_(self.student).get("/books/new/").status_code, 404)
        t = self.as_(self.t)
        self.assertEqual(t.get("/books/new/").status_code, 200)
        # Must confirm it is free to share, and use a readable file type.
        refused = t.post("/books/new/", self.book(confirm=None))
        self.assertContains(refused, "may be shared freely")
        wrong = t.post("/books/new/", self.book(file=SimpleUploadedFile("a.exe", b"x")))
        self.assertContains(wrong, "Use an EPUB")
        both = t.post("/books/new/", self.book(link="https://example.org/b"))
        self.assertContains(both, "not both")
        self.assertFalse(Resource.objects.filter(title="Notes on Soil").exists())
        self.assertRedirects(t.post("/books/new/", self.book()), "/books/")
        r = Resource.objects.get(title="Notes on Soil")
        self.assertEqual(r.institution, self.poly)
        self.assertEqual(r.formats, "EPUB")
        own = self.as_(self.student).get("/books/").content.decode()
        self.assertIn("Added at your institution", own)
        self.assertIn("Download Notes on Soil (EPUB", own)
        got = self.as_(self.student).get("/books/%d/file/" % r.pk)
        self.assertEqual(got.status_code, 200)
        self.assertIn("attachment", got["Content-Disposition"])
        self.assertEqual(b"".join(got.streaming_content), b"EPUB" * 50)
        # Another institution neither sees it nor can fetch it; nor can a visitor.
        self.assertNotIn("Notes on Soil", self.as_(self.far).get("/books/").content.decode())
        self.assertEqual(self.as_(self.far).get("/books/%d/file/" % r.pk).status_code, 404)
        self.assertEqual(Client().get("/books/%d/file/" % r.pk).status_code, 302)
        # Only the person who added it, or an administrator, can remove it.
        self.assertEqual(self.as_(self.hod).post("/books/%d/remove/" % r.pk).status_code, 404)
        self.assertEqual(self.as_(self.student).post("/books/%d/remove/" % r.pk).status_code, 404)
        self.assertRedirects(t.post("/books/%d/remove/" % r.pk), "/books/")
        self.assertFalse(Resource.objects.filter(pk=r.pk).exists())

    def test_administrator_book_reaches_every_institution(self):
        from .models import Resource

        owner = self.as_(self.owner)
        made = owner.post(
            "/books/new/",
            self.book(title="Open Algebra", file=None, link="https://example.org/algebra",
                      formats="Web pages"),
        )
        self.assertRedirects(made, "/books/")
        self.assertIsNone(Resource.objects.get(title="Open Algebra").institution)
        for person in (self.student, self.far, self.hod):
            self.assertIn("Open Algebra", self.as_(person).get("/books/").content.decode())
        shared = Resource.objects.get(title="OpenStax")
        self.assertEqual(self.as_(self.t).post("/books/%d/remove/" % shared.pk).status_code, 404)

    def test_institution_types(self):
        self.assertEqual(self.poly.get_kind_display(), "Polytechnic")
        self.assertEqual(Institution.objects.create(name="U").kind, "university")


class PublicPagesTests(TestCase):
    def test_website_and_manuals_for_invited_people(self):
        home = invited().get("/")
        self.assertEqual(home.status_code, 200)
        html = home.content.decode()
        self.assertEqual(html.count("<h1"), 1)
        for words in ("tertiary institutions in Nigeria", 'href="/login/"',
                      'href="/manual/students/"', 'href="/manual/lecturers/"',
                      'href="/guide/"', "enquiry@new-soft-group.net", "pilot"):
            self.assertIn(words, html)
        self.assertNotIn("demonstration", html.lower())
        self.assertNotIn("Enter as a student", html)
        for path, words in (
            ("/help/", "User manual for lecturers"),
            ("/manual/students/", "Send reason to my lecturer"),
            ("/manual/lecturers/", "Check structure"),
        ):
            page = invited().get(path)
            self.assertEqual(page.status_code, 200, path)
            self.assertContains(page, words)
            self.assertEqual(page.content.decode().count("<h1"), 1)
        self.assertEqual(invited().get("/manual/others/").status_code, 404)
        # Everything with records stays behind sign-in.
        for path in ("/courses/", "/books/", "/department/", "/text/", "/display/"):
            self.assertEqual(Client().get(path).status_code, 302, path)

    def test_no_demo_or_replit_configuration_is_shipped(self):
        from pathlib import Path
        from django.conf import settings

        root = Path(settings.BASE_DIR)
        self.assertFalse((root / ".replit").exists())
        self.assertFalse(settings.DEMO)
        self.assertIn("DEMO_MODE=0", (root / "deploy/env.example").read_text())

    def test_powered_by_newsoft_at_the_bottom_of_every_page(self):
        from pathlib import Path
        from django.conf import settings

        school = Institution.objects.create(name="Footer College", kind="education")
        people = {}
        for name, role in (("f1", "student"), ("f2", "lecturer"), ("f3", "hod")):
            people[role] = Person.objects.create_user(
                username=name, password="a private sentence 4 me", role=role,
                institution=school, email=name + "@example.com",
            )
        owner = Person.objects.create_superuser("f4", "f4@example.com", "x" * 20)
        visitor = invited()
        for path in ("/", "/login/", "/help/", "/guide/", "/manual/students/",
                     "/manual/lecturers/", "/install/", "/privacy/", "/nothing-here/"):
            html = visitor.get(path).content.decode()
            self.assertIn("Powered by Newsoft", html.split("<footer")[-1], path)
        for role, paths in (
            ("student", ("/courses/", "/books/", "/display/", "/text/", "/password/")),
            ("lecturer", ("/courses/", "/books/new/")),
            ("hod", ("/department/", "/books/")),
        ):
            client = Client()
            client.force_login(people[role])
            for path in paths:
                html = client.get(path).content.decode()
                self.assertIn("Powered by Newsoft", html.split("<footer")[-1], path)
        admin = Client()
        admin.force_login(owner)
        self.assertContains(admin.get("/admin/"), "Powered by Newsoft")
        # The reader (Home, Library, Messages) draws its footer in the script.
        self.assertIn("Powered by Newsoft", (Path(settings.BASE_DIR) / "static/app.js").read_text())
        self.assertIn("Powered by Newsoft", (Path(settings.BASE_DIR) / "templates/500.html").read_text())


ESSAY = (
    "Political participation is the set of activities through which ordinary citizens "
    "seek to influence who governs and what government does. Voting is the most common "
    "form but it is not the only one. Citizens also attend community meetings, join "
    "associations, sign petitions and contact their representatives about local problems."
)
OWN = (
    "In my town most young people follow politics on the radio and argue about it at the "
    "motor park, yet very few of them hold a voter card or attend ward meetings at all."
)


@override_settings(MEDIA_ROOT=MEDIA)
class SimilarityTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        from .models import Material

        cls.uni = Institution.objects.create(name="Sim School")

        def person(name, role="student"):
            return Person.objects.create_user(
                username=name, email=name + "@example.com", password="a private sentence 4 me",
                role=role, institution=cls.uni, first_name=name.title(), last_name="Test",
            )

        cls.t, cls.a1, cls.a2, cls.a3 = person("teach", "lecturer"), person("ada"), person("bayo"), person("chika")
        cls.c = Course.objects.create(institution=cls.uni, lecturer=cls.t, code="POL 1", title="Politics")
        cls.c.students.add(cls.a1, cls.a2, cls.a3)
        Material.objects.create(
            course=cls.c, title="Week one notes", count=1,
            sections=[{"heading": "Participation", "text": ESSAY}],
        )
        cls.work = Assignment.objects.create(
            course=cls.c, title="Essay", instructions="Discuss participation.",
            due=timezone.now() + timedelta(days=3), points=50,
        )
        cls.url = "/c/%d/assignments/%d/" % (cls.c.pk, cls.work.pk)
        Submission.objects.create(assignment=cls.work, student=cls.a2, text=OWN + " " + ESSAY)

    def setUp(self):
        cache.clear()

    def as_(self, person):
        client = Client()
        client.force_login(person)
        return client

    def test_engine(self):
        from . import similarity

        lib = similarity.Library(ignore="Discuss participation.")
        lib.add(("reading", 1), "Notes", ESSAY)
        same = lib.compare(ESSAY)
        self.assertEqual(same["percent"], 100)
        self.assertTrue(same["sources"][0]["passages"])
        self.assertEqual(lib.compare(OWN)["percent"], 0)
        mixed = lib.compare(OWN + " " + ESSAY)
        self.assertTrue(40 < mixed["percent"] < 90, mixed["percent"])
        # Case and punctuation do not hide a copy; the writer's own work is skipped.
        self.assertEqual(lib.compare(ESSAY.upper().replace(".", " !"))["percent"], 100)
        lib.add(("work", 7), "Mine", OWN)
        self.assertEqual(lib.compare(OWN, skip={("work", 7)})["percent"], 0)
        self.assertEqual(similarity.count("one two  three"), 3)

    def test_student_check_limits_and_privacy(self):
        from .models import SimilarityCheck

        s = self.as_(self.a1)
        page = s.get(self.url)
        self.assertContains(page, "3 of 3 checks left")
        # Copying a classmate and the reading is found, without naming the classmate.
        got = s.post(self.url, {"do": "check", "text": OWN + " " + ESSAY})
        html = got.content.decode()
        self.assertIn("Similarity result: 100%", html)
        self.assertIn("Another student’s answer to this assignment", html)
        self.assertIn("Course reading: Week one notes", html)
        self.assertNotIn("Bayo", html)
        self.assertIn("has not been handed in yet", html)
        self.assertIn("2 of 3 checks left", html)
        self.assertFalse(Submission.objects.filter(student=self.a1).exists())
        # Too short and too long do not use a check.
        self.assertContains(s.post(self.url, {"do": "check", "text": "Too short."}), "did not use a check")
        long = " ".join(["word%d" % n for n in range(2501)])
        self.assertContains(s.post(self.url, {"do": "check", "text": long}), "up to 2,500 words")
        self.assertEqual(SimilarityCheck.objects.filter(student=self.a1).count(), 1)
        exactly = " ".join(["term%d" % n for n in range(2500)])
        self.assertContains(s.post(self.url, {"do": "check", "text": exactly}), "Similarity result: 0%")
        self.assertContains(s.post(self.url, {"do": "check", "text": OWN}), "0 of 3 checks left")
        # The fourth check is refused.
        fourth = s.post(self.url, {"do": "check", "text": OWN})
        self.assertContains(fourth, "used all 3 similarity checks")
        self.assertEqual(SimilarityCheck.objects.filter(student=self.a1).count(), 3)
        # Another student still has three; the limit is per student and assignment.
        self.assertContains(self.as_(self.a3).get(self.url), "3 of 3 checks left")

    def test_lecturer_switch_and_report(self):
        from .models import SimilarityCheck

        t = self.as_(self.t)
        self.assertContains(t.get(self.url), "switched on")
        t.post(self.url, {"do": "student_check"})
        self.work.refresh_from_db()
        self.assertFalse(self.work.student_check)
        s = self.as_(self.a1)
        self.assertNotContains(s.get(self.url), "Check similarity")
        refused = s.post(self.url, {"do": "check", "text": OWN + " " + ESSAY})
        self.assertContains(refused, "switched off the similarity check")
        self.assertEqual(SimilarityCheck.objects.count(), 0)
        t.post(self.url, {"do": "student_check"})
        # After handing in, the lecturer's report names both students.
        s.post(self.url, {"text": ESSAY})
        report = t.get(self.url + "similarity/")
        html = report.content.decode()
        self.assertEqual(report.status_code, 200)
        self.assertIn("Ada Test", html)
        self.assertIn("Bayo Test", html)
        self.assertIn("100%", html)
        self.assertIn("does not search the internet", html)
        self.assertEqual(html.count("<h1"), 1)
        # Students cannot open the report, nor can another lecturer.
        self.assertEqual(s.get(self.url + "similarity/").status_code, 404)

    def test_attached_document_is_read(self):
        s = self.as_(self.a3)
        s.post(self.url, {"text": "", "file": SimpleUploadedFile("essay.txt", ESSAY.encode())})
        mine = Submission.objects.get(student=self.a3)
        self.assertIn("Political participation", mine.extracted)
        html = self.as_(self.t).get(self.url + "similarity/").content.decode()
        self.assertIn("Chika Test", html)


class SubscriptionTests(TestCase):
    def setUp(self):
        cache.clear()
        self.school = Institution.objects.create(name="Term School")
        self.person = Person.objects.create_user(
            username="sub", email="sub@example.com", password="a private sentence 4 me",
            role="student", institution=self.school,
        )
        self.client.force_login(self.person)

    def test_new_institution_has_a_year_and_renews_itself(self):
        today = timezone.localdate()
        self.assertEqual(self.school.subscription_ends, today + timedelta(days=365))
        self.assertTrue(self.school.auto_renew)
        self.assertEqual(self.school.status, "Active")
        # The year ended yesterday: it renews by itself and access continues.
        Institution.objects.filter(pk=self.school.pk).update(subscription_ends=today - timedelta(days=1))
        self.assertEqual(self.client.get("/courses/").status_code, 200)
        self.school.refresh_from_db()
        self.assertEqual(self.school.subscription_ends, today + timedelta(days=364))
        self.assertEqual(self.school.subscription_started, today)
        from .models import AuditEvent

        self.assertEqual(AuditEvent.objects.filter(action="subscription_renewed").count(), 1)
        # Several missed years still land on a date that is not in the past.
        Institution.objects.filter(pk=self.school.pk).update(subscription_ends=today - timedelta(days=800))
        self.school.refresh_from_db()
        self.assertTrue(self.school.current())
        self.assertGreaterEqual(self.school.subscription_ends, today)

    def test_renewal_off_pauses_access_and_keeps_records(self):
        today = timezone.localdate()
        Institution.objects.filter(pk=self.school.pk).update(
            subscription_ends=today - timedelta(days=1), auto_renew=False
        )
        for path in ("/", "/courses/", "/books/", "/text/"):
            page = self.client.get(path)
            self.assertEqual(page.status_code, 403, path)
            self.assertContains(page, "Access paused", status_code=403)
        self.assertEqual(self.client.get("/api/state/").status_code, 403)
        # Public help stays open, the person can sign out, and nothing was deleted.
        for path in ("/guide/", "/help/", "/manual/students/", "/offline/", "/privacy/"):
            self.assertEqual(self.client.get(path).status_code, 200, path)
        self.assertTrue(Person.objects.filter(pk=self.person.pk).exists())
        self.school.refresh_from_db()
        self.assertEqual(self.school.status, "Paused")
        # The last day itself is still inside the year.
        Institution.objects.filter(pk=self.school.pk).update(subscription_ends=today)
        self.assertEqual(self.client.get("/courses/").status_code, 200)
        # Renewing restores access at once.
        Institution.objects.filter(pk=self.school.pk).update(subscription_ends=today - timedelta(days=5))
        self.assertEqual(self.client.get("/courses/").status_code, 403)
        Institution.objects.filter(pk=self.school.pk).update(auto_renew=True)
        self.assertEqual(self.client.get("/courses/").status_code, 200)

    def test_invitation_to_a_paused_institution_waits(self):
        today = timezone.localdate()
        Institution.objects.filter(pk=self.school.pk).update(
            subscription_ends=today - timedelta(days=1), auto_renew=False
        )
        out = io.StringIO()
        call_command("invite", role="lecturer", institution="Term School", stdout=out)
        link = [w for w in out.getvalue().split() if "/invite/" in w][0]
        path = "/invite/" + link.split("/invite/")[1]
        self.assertContains(Client().get(path), "paused", status_code=403)

    def test_administrator_sees_and_renews(self):
        owner = Person.objects.create_superuser("boss", "boss@example.com", "x" * 20)
        admin = Client()
        admin.force_login(owner)
        listing = admin.get("/admin/classroom/institution/")
        self.assertContains(listing, "Term School")
        self.assertContains(listing, "Active")
        today = timezone.localdate()
        Institution.objects.filter(pk=self.school.pk).update(
            subscription_ends=today - timedelta(days=30), auto_renew=False
        )
        admin.post(
            "/admin/classroom/institution/",
            {"action": "renew_now", "_selected_action": [self.school.pk]},
        )
        self.school.refresh_from_db()
        self.assertEqual(self.school.subscription_ends, today + timedelta(days=365))


@override_settings(MEDIA_ROOT=MEDIA)
class OfflineTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        from .models import Material

        cls.uni = Institution.objects.create(name="Offline School")

        def person(name, role="student"):
            return Person.objects.create_user(
                username=name, email=name + "@example.com", password="a private sentence 4 me",
                role=role, institution=cls.uni,
            )

        cls.t, cls.s, cls.out = person("tutor", "lecturer"), person("learner"), person("stranger")
        cls.c = Course.objects.create(institution=cls.uni, lecturer=cls.t, code="BIO 1", title="Biology")
        cls.c.students.add(cls.s)
        cls.book = Material.objects.create(
            course=cls.c, title="Cells", count=1, sections=[{"heading": "Cell wall", "text": "Plants have one."}]
        )
        cls.hidden = Material.objects.create(
            course=cls.c, title="Draft", count=1, withdrawn=True, sections=[{"heading": "x", "text": "y"}]
        )
        cls.up = Video.objects.create(
            course=cls.c, title="Lecture 1", transcript="Spoken words.",
            file=SimpleUploadedFile("l1.mp3", b"ID3" + b"0" * 400),
        )
        cls.link = Video.objects.create(
            course=cls.c, title="Guest", transcript="Summary.", link="https://example.org/v"
        )

    def as_(self, person):
        client = Client()
        client.force_login(person)
        return client

    def test_offline_page_and_service_worker_are_public_and_hold_no_data(self):
        page = Client().get("/offline/")
        self.assertEqual(page.status_code, 200)
        html = page.content.decode()
        self.assertIn("365 days", html)
        self.assertEqual(html.count("<h1"), 1)
        self.assertNotIn("csrfmiddlewaretoken", html)
        same = self.as_(self.s).get("/offline/").content.decode()
        self.assertEqual(html, same)
        self.assertIn("blob:", page["Content-Security-Policy"])
        sw = Client().get("/sw.js")
        self.assertEqual(sw.status_code, 200)
        self.assertIn("javascript", sw["Content-Type"])
        self.assertEqual(sw["Service-Worker-Allowed"], "/")
        body = sw.content.decode()
        self.assertIn("365 * 24 * 60 * 60 * 1000", body)
        # It keeps only the Offline page and its files, never course pages.
        self.assertNotIn("/courses/", body)
        self.assertNotIn("/api/", body)

    def test_save_buttons_and_reading_data(self):
        s = self.as_(self.s)
        base = "/c/%d/" % self.c.pk
        own = s.get(base + "videos/%d/" % self.up.pk).content.decode()
        self.assertIn("Save for offline use", own)
        self.assertIn("recording-%d" % self.up.pk, own)
        linked = s.get(base + "videos/%d/" % self.link.pk).content.decode()
        self.assertNotIn("data-offline=", linked)
        self.assertIn("cannot be saved for offline use", linked)
        listing = s.get(base + "readings/").content.decode()
        self.assertIn("reading-%d" % self.book.pk, listing)
        data = s.get(base + "readings/%d/offline.json" % self.book.pk)
        self.assertEqual(data.json()["sections"][0]["heading"], "Cell wall")
        # Hidden readings and people outside the course get nothing.
        self.assertEqual(s.get(base + "readings/%d/offline.json" % self.hidden.pk).status_code, 404)
        self.assertEqual(self.as_(self.out).get(base + "readings/%d/offline.json" % self.book.pk).status_code, 404)
        self.assertEqual(Client().get(base + "readings/%d/offline.json" % self.book.pk).status_code, 302)


class RenewalNoticeTests(TestCase):
    def setUp(self):
        today = timezone.localdate()
        self.far = Institution.objects.create(name="Far School")
        self.near = Institution.objects.create(
            name="Near School", subscription_ends=today + timedelta(days=90)
        )
        self.off = Institution.objects.create(
            name="Off School", subscription_ends=today + timedelta(days=10), auto_renew=False
        )
        Institution.objects.create(name="Edge School", subscription_ends=today + timedelta(days=91))

    def run_command(self):
        out = io.StringIO()
        call_command("renewals", stdout=out)
        return out.getvalue()

    def test_administration_front_page_lists_them(self):
        owner = Person.objects.create_superuser("chair", "chair@example.com", "x" * 20)
        admin = Client()
        admin.force_login(owner)
        html = admin.get("/admin/").content.decode()
        self.assertIn("Subscriptions ending within 90 days", html)
        self.assertIn("Near School", html)
        self.assertIn("Off School", html)
        self.assertIn("Access will pause", html)
        self.assertNotIn("Far School", html.split("Subscriptions ending")[1].split("</table>")[0])
        self.assertNotIn("Edge School", html.split("Subscriptions ending")[1].split("</table>")[0])
        self.assertIn("info.ntt@proton.me", html)
        listing = admin.get("/admin/classroom/institution/").content.decode()
        self.assertIn("Days left", listing)
        # Nobody else sees it.
        self.assertNotIn("Near School", Client().get("/").content.decode())

    @override_settings(EMAIL_HOST="smtp.example.com", EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend")
    def test_email_goes_once_to_the_administrator(self):
        text = self.run_command()
        self.assertIn("Sent to info.ntt@proton.me", text)
        self.assertEqual(len(mail.outbox), 1)
        message = mail.outbox[0]
        self.assertEqual(message.to, ["info.ntt@proton.me"])
        self.assertIn("2 subscriptions ending within 90 days", message.subject)
        self.assertIn("Near School", message.body)
        self.assertIn("90 days left", message.body)
        self.assertIn("automatic renewal is OFF", message.body)
        self.assertNotIn("Far School", message.body)
        self.assertNotIn("Edge School", message.body)
        # The next day nothing is repeated.
        self.assertIn("No new subscription", self.run_command())
        self.assertEqual(len(mail.outbox), 1)
        # After the year renews, the following year is reported afresh.
        Institution.objects.filter(pk=self.near.pk).update(
            subscription_ends=timezone.localdate() - timedelta(days=1)
        )
        self.near.refresh_from_db()
        self.assertTrue(self.near.current())
        self.assertIsNone(self.near.renewal_noticed)

    def test_without_a_mail_server_nothing_is_marked_sent(self):
        text = self.run_command()
        self.assertIn("No mail server is set", text)
        self.assertEqual(len(mail.outbox), 0)
        self.near.refresh_from_db()
        self.assertIsNone(self.near.renewal_noticed)


class StudentIdTests(TestCase):
    PW = "a private sentence 4 me"

    @classmethod
    def setUpTestData(cls):
        cls.uni = Institution.objects.create(name="ID School")
        cls.other = Institution.objects.create(name="Other ID School")
        cls.dept = Department.objects.create(institution=cls.uni, name="Law")
        cls.dept2 = Department.objects.create(institution=cls.uni, name="Arts")

        def person(name, role, school=cls.uni, **more):
            return Person.objects.create_user(
                username=name, email=name + "@example.com", password=cls.PW, role=role,
                institution=school, first_name=name.title(), last_name="Test", **more,
            )

        cls.t = person("lect", "lecturer", department=cls.dept)
        cls.t2 = person("lect2", "lecturer", department=cls.dept2)
        cls.hod = person("hodlaw", "hod", department=cls.dept)
        cls.hod2 = person("hodarts", "hod", department=cls.dept2)
        cls.old = person("oldstudent", "student", student_id="law/001")
        cls.c = Course.objects.create(
            institution=cls.uni, department=cls.dept, lecturer=cls.t, code="LAW 1", title="Law"
        )
        cls.c.students.add(cls.old)
        cls.reg = "/c/%d/register/" % cls.c.pk

    def setUp(self):
        cache.clear()

    def as_(self, person):
        client = Client()
        client.force_login(person)
        return client

    def invite(self, **changes):
        data = {"do": "invite", "name": "Ngozi Eze", "email": "ngozi@example.edu.ng", "student_id": "law/2026/044"}
        data.update(changes)
        return self.as_(self.t).post(self.reg, data)

    def link_of(self, response):
        import re as _re

        return "/invite/" + _re.search(r"/invite/([\w-]+)/", response.content.decode()).group(1) + "/"

    def join(self, path, registration, username="ngozi"):
        return Client().post(
            path,
            {"first_name": "Ngozi", "last_name": "Eze", "username": username,
             "registration": registration, "password1": self.PW, "password2": self.PW},
        )

    def test_invite_needs_email_and_registration_number(self):
        self.assertContains(self.invite(student_id=""), "This field is required", status_code=400)
        self.assertContains(self.invite(email=""), "This field is required", status_code=400)
        # A number or an email address already in use is refused with the reason.
        self.assertContains(self.invite(student_id="LAW/001"), "already has an account", status_code=400)
        self.assertContains(self.invite(email="oldstudent@example.com"), "email address already exists", status_code=400)
        self.assertFalse(Invitation.objects.exists())
        made = self.invite()
        self.assertContains(made, "LAW/2026/044")
        self.assertEqual(Invitation.objects.get().student_id, "LAW/2026/044")
        # Inviting the same student again replaces the first link.
        self.invite()
        self.assertEqual(Invitation.objects.filter(revoked=False).count(), 1)
        self.assertEqual(Client().get(self.link_of(made)).status_code, 404)

    def test_student_id_must_match_then_account_waits_for_activation(self):
        path = self.link_of(self.invite())
        page = Client().get(path)
        self.assertContains(page, "Student registration number")
        self.assertContains(page, "ngozi@example.edu.ng")
        wrong = self.join(path, "LAW/2026/045")
        self.assertContains(wrong, "does not match the registration number")
        self.assertFalse(Person.objects.filter(username="ngozi").exists())
        student = Client()
        done = student.post(
            path,
            {"first_name": "Ngozi", "last_name": "Eze", "username": "ngozi",
             "registration": " law/2026/044 ", "email": "someone-else@example.com",
             "password1": self.PW, "password2": self.PW},
        )
        self.assertRedirects(done, "/", fetch_redirect_response=False)
        ngozi = Person.objects.get(username="ngozi")
        self.assertEqual(ngozi.student_id, "LAW/2026/044")
        self.assertEqual(ngozi.email, "ngozi@example.edu.ng")
        self.assertFalse(ngozi.activated)
        for path2 in ("/", "/courses/", "/books/", "/c/%d/" % self.c.pk):
            self.assertContains(student.get(path2), "Waiting for activation", status_code=403)
        self.assertEqual(student.get("/manual/students/").status_code, 200)
        # The lecturer sees the student waiting and activates.
        register = self.as_(self.t).get(self.reg).content.decode()
        self.assertIn("1 waiting for activation", register)
        self.assertIn("LAW/2026/044", register)
        self.as_(self.t).post(self.reg, {"do": "activate", "student": ngozi.pk})
        ngozi.refresh_from_db()
        self.assertTrue(ngozi.activated)
        self.assertEqual(ngozi.activated_by, self.t)
        self.assertEqual(student.get("/courses/").status_code, 200)
        self.assertIn("activated by Lect Test", self.as_(self.t).get(self.reg).content.decode())
        # The Head of Department can deactivate and activate too.
        self.as_(self.hod).post(self.reg, {"do": "deactivate", "student": ngozi.pk})
        self.assertEqual(student.get("/courses/").status_code, 403)
        self.as_(self.hod).post(self.reg, {"do": "activate", "student": ngozi.pk})
        ngozi.refresh_from_db()
        self.assertEqual(ngozi.activated_by, self.hod)
        self.assertEqual(student.get("/courses/").status_code, 200)

    def test_register_is_for_the_lecturer_and_the_head_of_department_only(self):
        for person in (self.t, self.hod):
            page = self.as_(person).get(self.reg)
            self.assertEqual(page.status_code, 200)
            self.assertContains(page, "LAW/001")
            self.assertEqual(page.content.decode().count("<h1"), 1)
        self.assertNotContains(self.as_(self.hod).get(self.reg), "Create invitation")
        for person in (self.t2, self.hod2, self.old):
            self.assertEqual(self.as_(person).get(self.reg).status_code, 404)
            self.assertEqual(
                self.as_(person).post(self.reg, {"do": "deactivate", "student": self.old.pk}).status_code, 404
            )
        self.assertEqual(Client().get(self.reg).status_code, 302)
        sheet = self.as_(self.hod).get(self.reg + "?format=csv")
        self.assertIn("Oldstudent Test,LAW/001,oldstudent@example.com,oldstudent,Active", sheet.content.decode())
        self.assertContains(self.as_(self.hod).get("/department/"), self.reg)
        self.assertContains(self.as_(self.hod).get("/department/"), "Waiting for activation")

    def test_sign_in_with_student_id_and_unique_per_institution(self):
        from django.db import IntegrityError, transaction

        c = Client()
        self.assertRedirects(
            c.post("/login/", {"username": " law/001 ", "password": self.PW}), "/", fetch_redirect_response=False
        )
        self.assertEqual(Client().post("/login/", {"username": "LAW/001", "password": "wrong password"}).status_code, 200)
        with self.assertRaises(IntegrityError), transaction.atomic():
            Person.objects.create_user(
                username="twin", password=self.PW, role="student", institution=self.uni, student_id="LAW/001"
            )
        # The same number at another institution is allowed; the password decides.
        Person.objects.create_user(
            username="far", email="far@example.com", password="another private sentence 9",
            role="student", institution=self.other, student_id="LAW/001",
        )
        cache.clear()
        far = Client()
        far.post("/login/", {"username": "law/001", "password": "another private sentence 9"})
        self.assertEqual(far.get("/api/state/").json()["me"]["school"], "Other ID School")
        # People without a number are not matched by an empty one.
        self.assertEqual(Client().post("/login/", {"username": "", "password": self.PW}).status_code, 200)

    def test_registration_number_shows_on_registers(self):
        t = self.as_(self.t)
        base = "/c/%d/" % self.c.pk
        work = Assignment.objects.create(
            course=self.c, title="Brief", instructions="Write.", due=timezone.now() + timedelta(days=2), points=10
        )
        Submission.objects.create(assignment=work, student=self.old, text="My answer to the brief is short.")
        live = LiveClass.objects.create(course=self.c, title="Class", starts=timezone.now(), minutes=60)
        for path in ("grades/", "assignments/%d/" % work.pk, "assignments/%d/similarity/" % work.pk, "live/%d/" % live.pk):
            self.assertContains(t.get(base + path), "LAW/001")
        self.assertIn("Oldstudent Test,LAW/001,oldstudent", t.get(base + "grades/?format=csv").content.decode())
        self.assertIn("LAW/001", t.get(base + "live/%d/?format=csv" % live.pk).content.decode())


class HiddenFromThePublicTests(TestCase):
    """The general public sees a sign-in form and nothing about the platform."""

    def test_a_stranger_sees_only_sign_in(self):
        stranger = Client()
        for path in ("/", "/login/"):
            page = stranger.get(path)
            self.assertEqual(page.status_code, 200)
            html = page.content.decode()
            self.assertIn("Sign in", html)
            self.assertIn("by invitation only", html)
            for words in ("tertiary", "blind", "lecturer", "Free books", "manual",
                          "enquiry@", "/guide/", "/help/", "/install/", "/privacy/"):
                self.assertNotIn(words, html, words)
            self.assertIn("noindex", html)
            self.assertIn("noindex", page["X-Robots-Tag"])
        for path in ("/guide/", "/help/", "/manual/students/", "/manual/lecturers/",
                     "/install/", "/privacy/", "/courses/", "/books/", "/department/",
                     "/text/", "/display/", "/c/1/", "/c/1/register/"):
            page = stranger.get(path)
            self.assertEqual(page.status_code, 302, path)
            self.assertTrue(page["Location"].startswith("/login/"), path)
        robots = stranger.get("/robots.txt")
        self.assertEqual(robots.content.decode(), "User-agent: *\nDisallow: /\n")
        self.assertEqual(stranger.get("/invite/not-a-real-link/").status_code, 404)
        # A guessed invitation does not open anything.
        self.assertEqual(stranger.get("/guide/").status_code, 302)

    def test_an_invitation_link_opens_the_guide_and_manuals(self):
        school = Institution.objects.create(name="Hidden School")
        invite, token = Invitation.issue(role="lecturer", institution=school, name="New", email="n@example.com")
        guest = Client()
        self.assertEqual(guest.get("/guide/").status_code, 302)
        self.assertEqual(guest.get("/invite/%s/" % token).status_code, 200)
        for path in ("/guide/", "/help/", "/manual/lecturers/", "/install/", "/privacy/", "/"):
            self.assertEqual(guest.get(path).status_code, 200, path)
        self.assertContains(guest.get("/"), "tertiary institutions in Nigeria")
        # Still nothing with records.
        self.assertEqual(guest.get("/courses/").status_code, 302)
        self.assertEqual(guest.get("/books/").status_code, 302)
        # A cancelled invitation opens nothing in a new browser.
        Invitation.objects.filter(pk=invite.pk).update(revoked=True)
        late = Client()
        self.assertEqual(late.get("/invite/%s/" % token).status_code, 404)
        self.assertEqual(late.get("/guide/").status_code, 302)

    def test_signed_in_people_keep_help_and_signing_out_hides_it_again(self):
        school = Institution.objects.create(name="Hidden School 2")
        person = Person.objects.create_user(
            username="inside", password="a private sentence 4 me", role="student", institution=school
        )
        c = Client()
        c.force_login(person)
        for path in ("/guide/", "/help/", "/manual/students/", "/privacy/"):
            self.assertEqual(c.get(path).status_code, 200, path)
        c.post("/logout/")
        self.assertEqual(c.get("/guide/").status_code, 302)


MAILING = dict(EMAIL_HOST="smtp.example.com", EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend")


class PasswordResetTests(TestCase):
    OLD, NEW = "a private sentence 4 me", "a brand new sentence 77"

    def setUp(self):
        cache.clear()
        mail.outbox.clear()
        self.school = Institution.objects.create(name="Reset School")
        self.person = Person.objects.create_user(
            username="forgetful", email="Forgetful@Example.com", password=self.OLD,
            role="student", institution=self.school, student_id="RS/001", must_change=True,
        )

    def link(self):
        import re as _re

        return _re.search(r"https?://[^/]+(/password/reset/\S+/)", mail.outbox[-1].body).group(1)

    def test_without_a_mail_server_it_says_so_and_sends_nothing(self):
        page = Client().get("/password/forgot/")
        self.assertContains(page, "not switched on yet")
        self.assertNotContains(page, "<form")
        Client().post("/password/forgot/", {"email": "forgetful@example.com"})
        self.assertEqual(len(mail.outbox), 0)
        self.assertContains(Client().get("/login/"), 'href="/password/forgot/"')

    @override_settings(**MAILING)
    def test_reset_by_email_from_start_to_finish(self):
        c = Client()
        self.assertContains(c.get("/password/forgot/"), "Send the reset link")
        # An unknown address gets the same answer and no message.
        unknown = c.post("/password/forgot/", {"email": "nobody@example.com"})
        self.assertRedirects(unknown, "/password/forgot/sent/")
        self.assertEqual(len(mail.outbox), 0)
        known = c.post("/password/forgot/", {"email": "forgetful@example.com"})
        self.assertRedirects(known, "/password/forgot/sent/")
        self.assertContains(c.get("/password/forgot/sent/"), "If that address has an account")
        self.assertEqual(len(mail.outbox), 1)
        message = mail.outbox[0]
        self.assertEqual(message.to, ["Forgetful@example.com"])
        self.assertIn("two hours", message.body)
        self.assertNotIn("forgetful", message.body.replace(message.to[0], ""))
        path = self.link()
        page = c.get(path, follow=True)
        self.assertContains(page, "Choose a new password")
        form_path = page.redirect_chain[-1][0]
        weak = c.post(form_path, {"new_password1": "short", "new_password2": "short"})
        self.assertContains(weak, "The password was not changed")
        done = c.post(form_path, {"new_password1": self.NEW, "new_password2": self.NEW})
        self.assertRedirects(done, "/password/reset/done/")
        self.assertContains(c.get("/password/reset/done/"), "Password changed")
        self.person.refresh_from_db()
        self.assertTrue(self.person.check_password(self.NEW))
        self.assertFalse(self.person.must_change)
        # The new password works with the email address and the registration number.
        for name in ("forgetful@example.com", "rs/001"):
            self.assertRedirects(
                Client().post("/login/", {"username": name, "password": self.NEW}), "/", fetch_redirect_response=False
            )
        self.assertEqual(Client().post("/login/", {"username": "forgetful", "password": self.OLD}).status_code, 200)
        # The link works once.
        self.assertContains(Client().get(path, follow=True), "This link no longer works")
        from .models import AuditEvent

        self.assertTrue(AuditEvent.objects.filter(action="password_reset", actor=self.person).exists())

    @override_settings(**MAILING)
    def test_limits_expiry_and_who_gets_no_link(self):
        c = Client()
        for _ in range(5):
            c.post("/password/forgot/", {"email": "forgetful@example.com"})
        self.assertEqual(len(mail.outbox), 3)
        cache.clear()
        mail.outbox.clear()
        # A deactivated account gets no link.
        Person.objects.filter(pk=self.person.pk).update(is_active=False)
        c.post("/password/forgot/", {"email": "forgetful@example.com"})
        self.assertEqual(len(mail.outbox), 0)
        Person.objects.filter(pk=self.person.pk).update(is_active=True)
        c.post("/password/forgot/", {"email": "forgetful@example.com"})
        path = self.link()
        # After two hours the link is dead.
        with self.settings(PASSWORD_RESET_TIMEOUT=-1):
            self.assertContains(Client().get(path, follow=True), "This link no longer works")
        # A made-up link opens nothing.
        self.assertContains(Client().get("/password/reset/MQ/abc-def/", follow=True), "no longer works")

    @override_settings(**MAILING)
    def test_a_locked_out_person_can_sign_in_after_reset(self):
        c = Client()
        for _ in range(8):
            c.post("/login/", {"username": "forgetful@example.com", "password": "wrong guess here"})
        self.assertContains(
            Client().post("/login/", {"username": "forgetful@example.com", "password": self.OLD}),
            "Sign-in paused", status_code=429,
        )
        Client().post("/password/forgot/", {"email": "forgetful@example.com"})
        page = c.get(self.link(), follow=True)
        c.post(page.redirect_chain[-1][0], {"new_password1": self.NEW, "new_password2": self.NEW})
        self.assertRedirects(
            Client().post("/login/", {"username": "forgetful@example.com", "password": self.NEW}),
            "/", fetch_redirect_response=False,
        )


@override_settings(MEDIA_ROOT=MEDIA)
class SlowConnectionTests(TestCase):
    def test_pages_are_compressed_and_files_are_not(self):
        page = Client().get("/login/", HTTP_ACCEPT_ENCODING="gzip")
        self.assertEqual(page["Content-Encoding"], "gzip")
        plain = Client().get("/login/")
        self.assertNotIn("Content-Encoding", plain)
        self.assertLess(len(page.content), len(plain.content) * 0.7)
        school = Institution.objects.create(name="Slow School")
        t = Person.objects.create_user(username="st", password="x" * 14, role="lecturer", institution=school)
        course = Course.objects.create(institution=school, lecturer=t, code="S 1", title="Slow")
        v = Video.objects.create(
            course=course, title="Talk", transcript="Words.", file=SimpleUploadedFile("t.mp3", b"ID3" + b"0" * 5000)
        )
        c = Client()
        c.force_login(t)
        media = c.get("/c/%d/videos/%d/file/" % (course.pk, v.pk), HTTP_ACCEPT_ENCODING="gzip")
        self.assertNotIn("Content-Encoding", media)
        self.assertEqual(media["Accept-Ranges"], "bytes")
        from .models import Material

        Material.objects.create(
            course=course, title="Long", count=1, sections=[{"heading": "H", "text": "word " * 300}]
        )
        data = c.get("/api/state/", HTTP_ACCEPT_ENCODING="gzip")
        self.assertEqual(data["Content-Encoding"], "gzip")
        html = c.get("/c/%d/videos/%d/" % (course.pk, v.pk)).content.decode()
        self.assertIn('preload="none"', html)
        self.assertIn("data-slow", html)

    def test_styles_and_scripts_carry_the_release_number(self):
        from django.conf import settings

        tag = "?v=" + settings.VERSION
        html = Client().get("/login/").content.decode()
        self.assertIn("/static/style.css" + tag, html)
        self.assertIn("/static/basic.js" + tag, html)
        self.assertEqual(
            settings.STORAGES["staticfiles"]["BACKEND"], "whitenoise.storage.CompressedStaticFilesStorage"
        )


class ManualDownloadTests(TestCase):
    def test_downloads_for_students_lecturers_and_the_guide(self):
        from pathlib import Path
        from django.conf import settings

        c = invited()
        for who, path, words in (
            ("students", "/manual/students/", "Send reason to my lecturer"),
            ("lecturers", "/manual/lecturers/", "Class register"),
            ("guide", "/guide/", "TalkBack"),
        ):
            page = c.get(path).content.decode()
            self.assertIn(path + "download/pdf/", page)
            self.assertIn(path + "download/web/", page)
            web = c.get(path + "download/web/")
            self.assertEqual(web.status_code, 200)
            self.assertIn("attachment", web["Content-Disposition"])
            self.assertIn(".html", web["Content-Disposition"])
            html = web.content.decode()
            self.assertIn(words, html)
            self.assertEqual(html.count("<h1"), 1)
            # One self-contained file: no outside styles, scripts or site menus.
            for unwanted in ("<script", "<link", "/static/", "download/pdf", "<header", "csrfmiddlewaretoken"):
                self.assertNotIn(unwanted, html, unwanted)
            self.assertIn('href="https://', html)
            self.assertNotIn('href="/', html)
            self.assertIn("Powered by Newsoft", html)
            self.assertLess(len(web.content), 40000)
            pdf = c.get(path + "download/pdf/")
            self.assertEqual(pdf.status_code, 200)
            self.assertEqual(pdf["Content-Type"], "application/pdf")
            self.assertIn(".pdf", pdf["Content-Disposition"])
            self.assertEqual(b"".join(pdf.streaming_content)[:5], b"%PDF-")
        self.assertIn("/manual/students/download/pdf/", c.get("/help/").content.decode())
        self.assertEqual(c.get("/manual/students/download/doc/").status_code, 404)
        self.assertEqual(c.get("/manual/others/download/pdf/").status_code, 404)
        # Hidden from strangers like the manuals themselves.
        for path in ("/manual/students/download/pdf/", "/manual/lecturers/download/web/", "/guide/download/pdf/"):
            self.assertEqual(Client().get(path).status_code, 302, path)
        self.assertEqual(len(list((Path(settings.BASE_DIR) / "docs" / "manuals").glob("*.pdf"))), 4)
