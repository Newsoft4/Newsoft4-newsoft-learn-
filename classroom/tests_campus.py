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
        self.assertIn("Student Test,student,41.5,41.5", sheet)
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
        c = Client()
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
        ok = Client().get("/privacy/", HTTP_HOST="www.learn.newsoftplc.net")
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

    def test_guide_is_open_and_structured(self):
        page = Client().get("/guide/")
        self.assertEqual(page.status_code, 200)
        html = page.content.decode()
        self.assertEqual(html.count("<h1"), 1)
        for words in ("TalkBack", "VoiceOver", "NVDA", "Skip to main content",
                      "Cannot attend?", "braille file", "For lecturers"):
            self.assertIn(words, html)
        self.assertIn('href="/guide/"', Client().get("/login/").content.decode())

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
    def test_public_website_and_manuals(self):
        home = Client().get("/")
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
            page = Client().get(path)
            self.assertEqual(page.status_code, 200, path)
            self.assertContains(page, words)
            self.assertEqual(page.content.decode().count("<h1"), 1)
        self.assertEqual(Client().get("/manual/others/").status_code, 404)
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
        visitor = Client()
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
