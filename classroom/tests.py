import io
import zipfile
from datetime import timedelta

from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import Client, TestCase
from django.utils import timezone

from .models import (
    AuditEvent,
    Course,
    Institution,
    Material,
    Message,
    Person,
    Progress,
    Thread,
)
from .views import sections



def invited():
    """A browser in which a valid invitation link has been opened."""
    client = Client()
    session = client.session
    session["invited"] = True
    session.save()
    return client

class LearnTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.uni = Institution.objects.create(name="School A")
        cls.college = Institution.objects.create(name="School B")

        def person(name, role="student", school=cls.uni):
            return Person.objects.create_user(
                username=name, role=role, institution=school
            )

        cls.t = person("lecturer", "lecturer")
        cls.t2 = person("lecturer2", "lecturer")
        cls.student = person("student")
        cls.peer = person("peer")
        cls.other = person("other", school=cls.college)
        cls.c = Course.objects.create(
            institution=cls.uni, lecturer=cls.t, code="POL 101", title="Politics"
        )
        cls.c.students.add(cls.student, cls.peer)
        cls.b = Material.objects.create(
            course=cls.c,
            title="A reading",
            count=2,
            sections=sections("# A\nOpening\n\n# B\nClosing"),
        )

    def post(self, u, action, **kw):
        self.client.force_login(u)
        return self.client.post(
            "/api/" + action + "/", kw, content_type="application/json"
        )

    def test_login_and_csrf(self):
        self.assertEqual(self.client.get("/api/state/").status_code, 401)
        self.assertEqual(self.client.get("/text/").status_code, 302)
        c = Client(enforce_csrf_checks=True)
        c.force_login(self.student)
        self.assertEqual(c.post("/api/join/", {}).status_code, 403)
        self.assertIn("no-store", c.get("/")["Cache-Control"])
        self.assertIn("frame-ancestors 'none'", c.get("/")["Content-Security-Policy"])

    def test_institution_and_access(self):
        self.assertEqual(
            self.post(self.other, "join", code=self.c.invite).status_code, 400
        )
        for u in self.other, self.t2:
            self.client.force_login(u)
            self.assertEqual(self.client.get("/api/state/").json()["books"], [])
            for url in [
                f"/api/book/{self.b.pk}/",
                f"/text/{self.b.pk}/",
                f"/api/roster/{self.c.pk}/",
            ]:
                self.assertEqual(self.client.get(url).status_code, 404)
        self.c.students.add(self.other)
        self.client.force_login(self.other)
        self.assertEqual(self.client.get("/api/state/").json()["books"], [])

    def test_role_boundaries(self):
        for u in self.student, self.t2:
            self.assertEqual(
                self.post(
                    u, "publish", course=self.c.pk, title="No", body="something"
                ).status_code,
                404,
            )
        self.assertEqual(
            self.post(self.student, "create", code="X", title="X").status_code, 404
        )
        self.assertEqual(
            self.post(
                self.t, "ask", book=self.b.pk, section=0, message="Hi"
            ).status_code,
            404,
        )
        self.assertEqual(
            self.post(self.student, "rotate", course=self.c.pk).status_code, 404
        )

    def test_join_publish_and_read(self):
        r = self.post(self.t, "create", code="lit 120", title="Literature")
        c = Course.objects.get(pk=r.json()["course"])
        self.assertEqual(
            self.post(self.student, "join", code=c.invite.lower()).status_code, 200
        )
        result = self.post(
            self.t,
            "publish",
            course=c.pk,
            title="New",
            body="# One\nBody\n\n# Two\n<text>",
        )
        self.client.force_login(self.student)
        pk = result.json()["book"]
        self.assertEqual(
            self.client.get(f"/api/book/{pk}/").json()["sections"][1]["heading"], "Two"
        )
        self.assertContains(self.client.get(f"/text/{pk}/"), "&lt;text&gt;")
        self.assertNotContains(self.client.get("/api/state/"), c.invite)
        self.assertEqual(
            self.post(
                self.t, "publish", course=c.pk, title="New", body="# No paragraphs"
            ).status_code,
            400,
        )

    def test_section_bookmark_persistence(self):
        self.assertEqual(
            self.post(
                self.student, "progress", section=200, book=self.b.pk
            ).status_code,
            400,
        )
        self.post(
            self.student,
            "progress",
            section=1,
            bookmark=0,
            book=self.b.pk,
            finished=True,
        )
        self.client.logout()
        self.client.force_login(self.student)
        b = self.client.get("/api/state/").json()["books"][0]
        self.assertEqual((b["section"], b["bookmark"], b["finished"]), (1, 0, True))
        self.assertFalse(Progress.objects.filter(student=self.peer).exists())
        self.post(self.student, "progress", section=1, bookmark=None, book=self.b.pk)
        self.assertIsNone(Progress.objects.get(student=self.student).bookmark)

    def test_thread_privacy_reply_and_read_receipts(self):
        pk = self.post(
            self.student, "ask", book=self.b.pk, section=1, message="Question?"
        ).json()["thread"]
        self.assertEqual(Thread.objects.get(pk=pk).topic, "B")
        for u in self.peer, self.other, self.t2:
            self.client.force_login(u)
            self.assertEqual(self.client.get(f"/api/thread/{pk}/").status_code, 404)
            self.assertEqual(self.client.get("/api/state/").json()["threads"], [])
            self.assertEqual(
                self.post(u, "reply", thread=pk, message="No").status_code, 404
            )
        self.client.force_login(self.t)
        self.assertTrue(self.client.get("/api/state/").json()["threads"][0]["unread"])
        self.post(self.t, "reply", thread=pk, message="Yes.")
        self.client.force_login(self.student)
        self.assertEqual(
            len(self.client.get(f"/api/thread/{pk}/").json()["messages"]), 2
        )
        self.assertTrue(self.client.get("/api/state/").json()["threads"][0]["unread"])
        self.post(self.student, "seen", thread=pk, through=Message.objects.last().id)
        self.assertFalse(self.client.get("/api/state/").json()["threads"][0]["unread"])

    def test_revocation_and_code_rotation(self):
        pk = self.post(
            self.student, "ask", book=self.b.pk, section=0, message="Hello"
        ).json()["thread"]
        old = self.c.invite
        self.post(self.t, "remove", course=self.c.pk, student=self.student.pk)
        self.assertEqual(self.post(self.student, "join", code=old).status_code, 400)
        self.assertEqual(
            self.post(self.student, "reply", thread=pk, message="Sorry").status_code,
            404,
        )
        self.assertEqual(self.client.get(f"/api/book/{self.b.pk}/").status_code, 404)
        self.assertEqual(
            self.post(self.t, "reply", thread=pk, message="Sorry").status_code, 404
        )

    def test_text_and_word(self):
        def upload(filename, content):
            return self.client.post(
                "/api/import/", {"file": SimpleUploadedFile(filename, content)}
            )

        self.client.force_login(self.t)
        self.assertEqual(upload("a.txt", b"Hello").json()["text"], "Hello")
        self.assertEqual(upload("a.pdf", b"bad document").status_code, 400)
        self.assertEqual(upload("a.docx", b"bad zip").status_code, 400)
        stream = io.BytesIO()
        with zipfile.ZipFile(stream, "w") as z:
            z.writestr(
                "word/document.xml",
                '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:p><w:r><w:t>Class text</w:t></w:r></w:p></w:document>',
            )
        self.assertEqual(
            upload("a.docx", stream.getvalue()).json()["text"], "Class text"
        )
        self.client.force_login(self.peer)
        self.assertEqual(upload("a.txt", b"No").status_code, 404)

    def test_invalid_messages_no_partial_thread(self):
        for text in ["  ", "x" * 3001]:
            self.assertEqual(
                self.post(
                    self.student, "ask", book=self.b.pk, section=0, message=text
                ).status_code,
                400,
            )
        self.assertFalse(Thread.objects.exists())
        with self.assertRaises(CommandError):
            call_command("training")

    def test_speech_access_and_audio(self):
        path = f"/speech/{self.b.pk}/0/0/"
        self.client.force_login(self.other)
        self.assertEqual(self.client.get(path).status_code, 404)
        self.client.force_login(self.student)
        r = self.client.get(path)
        self.assertEqual(r["Content-Type"], "audio/mpeg")
        self.assertGreater(len(r.content), 1000)
        self.assertEqual(self.client.get(f"/speech/{self.b.pk}/99/0/").status_code, 404)

    def test_operator_creates_institution_user(self):
        admin = Person.objects.create_superuser(
            username="admin", password="ExclusivelyForThisTest.42"
        )
        self.client.force_login(admin)
        self.assertEqual(
            self.client.get("/admin/classroom/person/add/").status_code, 200
        )
        r = self.client.post(
            "/admin/classroom/person/add/",
            {
                "username": "campus-teacher",
                "first_name": "Test",
                "last_name": "Teacher",
                "usable_password": "true",
                "password1": "Temporary.Course.1257",
                "password2": "Temporary.Course.1257",
                "institution": self.uni.pk,
                "role": "lecturer",
                "_save": "Save",
            },
        )
        self.assertEqual(r.status_code, 302)
        created = Person.objects.get(username="campus-teacher")
        self.assertFalse(created.is_staff)
        self.assertEqual(created.role, "lecturer")
        self.assertEqual(created.institution, self.uni)

    def test_withdrawal_and_unread(self):
        self.post(self.student, "ask", book=self.b.id, section=0, message="Test")
        self.client.force_login(self.t)
        self.assertEqual(self.client.get("/api/unread/").json()["total"], 1)
        self.assertEqual(
            self.post(
                self.t2, "visibility", book=self.b.pk, withdrawn=True
            ).status_code,
            404,
        )
        self.assertEqual(
            self.post(self.t, "visibility", book=self.b.pk, withdrawn=True).status_code,
            200,
        )
        self.client.force_login(self.student)
        self.assertEqual(self.client.get(f"/api/book/{self.b.pk}/").status_code, 404)
        self.assertEqual(self.client.get(f"/speech/{self.b.pk}/0/0/").status_code, 404)
        self.assertEqual(self.client.get("/api/state/").json()["threads"], [])
        self.post(self.t, "visibility", book=self.b.pk, withdrawn=False)
        self.client.force_login(self.student)
        self.assertEqual(self.client.get(f"/text/{self.b.pk}/").status_code, 200)


class ReleaseTests(LearnTests):
    """Checks added in release 1.1. Also re-runs the pilot checks above."""

    def setUp(self):
        from django.core.cache import cache

        cache.clear()

    def test_issued_password_must_be_replaced(self):
        u = Person.objects.create_user(
            username="fresh",
            password="Issued.By.Operator.77",
            institution=self.uni,
            must_change=True,
        )
        self.client.force_login(u)
        self.assertRedirects(self.client.get("/"), "/password/")
        self.assertEqual(self.client.get("/api/state/").status_code, 403)
        self.assertEqual(self.client.get("/text/").status_code, 302)
        r = self.client.post(
            "/password/",
            {
                "old_password": "Issued.By.Operator.77",
                "new_password1": "a private sentence 4 me",
                "new_password2": "a private sentence 4 me",
            },
        )
        self.assertRedirects(r, "/", fetch_redirect_response=False)
        u.refresh_from_db()
        self.assertFalse(u.must_change)
        self.assertEqual(self.client.get("/api/state/").status_code, 200)
        self.assertTrue(AuditEvent.objects.filter(action="password_changed").exists())

    def test_operator_issued_accounts_are_flagged(self):
        admin = Person.objects.create_superuser(
            username="admin2", password="ExclusivelyForThisTest.42"
        )
        self.client.force_login(admin)
        self.client.post(
            "/admin/classroom/person/add/",
            {
                "username": "new-student",
                "first_name": "New",
                "last_name": "Student",
                "usable_password": "true",
                "password1": "Temporary.Course.1257",
                "password2": "Temporary.Course.1257",
                "institution": self.uni.pk,
                "role": "student",
                "_save": "Save",
            },
        )
        self.assertTrue(Person.objects.get(username="new-student").must_change)
        self.assertEqual(
            self.client.get("/admin/classroom/auditevent/").status_code, 200
        )
        self.assertEqual(
            self.client.get("/admin/classroom/auditevent/add/").status_code, 403
        )

    def test_revise_keeps_places_and_conversations(self):
        pk = self.post(
            self.student, "ask", book=self.b.pk, section=1, message="About B"
        ).json()["thread"]
        self.post(self.student, "progress", book=self.b.pk, section=1, bookmark=1)
        for u in self.student, self.t2:
            self.assertEqual(
                self.post(
                    u, "revise", book=self.b.pk, title="X", body="# A\nNew"
                ).status_code,
                404,
            )
        r = self.post(
            self.t, "revise", book=self.b.pk, title="Corrected", body="# A\nNew text"
        )
        self.assertEqual(r.status_code, 200)
        p = Progress.objects.get(student=self.student)
        self.assertEqual((p.section, p.bookmark), (0, None))
        self.assertEqual(Thread.objects.get(pk=pk).section, 0)
        self.client.force_login(self.student)
        state = self.client.get("/api/state/").json()
        self.assertEqual(state["books"][0]["title"], "Corrected")
        self.assertEqual(len(state["threads"]), 1)
        self.assertEqual(
            self.post(
                self.t, "revise", book=self.b.pk, title="Bad", body="# Empty"
            ).status_code,
            400,
        )

    def test_lecturer_totals_and_needs_reply(self):
        self.post(self.student, "progress", book=self.b.pk, section=1, finished=True)
        self.post(self.peer, "progress", book=self.b.pk, section=0)
        pk = self.post(
            self.student, "ask", book=self.b.pk, section=0, message="Q"
        ).json()["thread"]
        self.client.force_login(self.t)
        state = self.client.get("/api/state/").json()
        self.assertEqual(
            (state["books"][0]["opened"], state["books"][0]["done"]), (2, 1)
        )
        self.assertEqual(state["courses"][0]["students"], 2)
        self.assertTrue(state["threads"][0]["waiting"])
        self.post(self.t, "reply", thread=pk, message="A")
        self.client.force_login(self.t)
        self.assertFalse(self.client.get("/api/state/").json()["threads"][0]["waiting"])
        self.client.force_login(self.student)
        student = self.client.get("/api/state/").json()
        self.assertNotIn("opened", student["books"][0])
        self.assertNotIn("students", student["courses"][0])

    def test_export_holds_only_own_records(self):
        pk = self.post(
            self.student, "ask", book=self.b.pk, section=0, message="Mine"
        ).json()["thread"]
        self.post(self.t, "reply", thread=pk, message="Lecturer words")
        self.client.force_login(self.student)
        r = self.client.get("/api/export/")
        self.assertEqual(r.json()["profile"]["username"], "student")
        self.assertContains(r, "Mine")
        self.assertNotContains(r, "Lecturer words")
        self.assertTrue(AuditEvent.objects.filter(action="data_exported").exists())

    def test_hourly_limits(self):
        from . import views

        old = dict(views.LIMITS)
        views.LIMITS.update(join=2, speech=1)
        try:
            codes = [
                self.post(self.student, "join", code="0" * 12).status_code
                for _ in range(3)
            ]
            self.assertEqual(codes, [400, 400, 429])
            self.client.force_login(self.student)
            path = f"/speech/{self.b.pk}/0/0/"
            self.assertEqual(self.client.get(path).status_code, 200)
            self.assertEqual(self.client.get(path).status_code, 429)
        finally:
            views.LIMITS.clear()
            views.LIMITS.update(old)

    def test_text_only_question_and_reply(self):
        self.client.force_login(self.student)
        r = self.client.post(
            f"/text/{self.b.pk}/", {"section": "2", "message": "Plain question"}
        )
        t = Thread.objects.get()
        self.assertRedirects(r, f"/text/messages/{t.pk}/")
        self.assertEqual(t.topic, "B")
        self.assertEqual(
            self.client.post(
                f"/text/{self.b.pk}/", {"section": "9", "message": "x"}
            ).status_code,
            400,
        )
        self.client.force_login(self.peer)
        self.assertEqual(self.client.get(f"/text/messages/{t.pk}/").status_code, 404)
        self.client.force_login(self.t)
        self.assertEqual(
            self.client.post(
                f"/text/{self.b.pk}/", {"section": "1", "message": "No"}
            ).status_code,
            404,
        )
        self.assertContains(self.client.get("/text/messages/"), "(new)")
        self.assertContains(
            self.client.get(f"/text/messages/{t.pk}/"), "Plain question"
        )
        self.client.post(f"/text/messages/{t.pk}/", {"message": "Plain <b>reply</b>"})
        self.client.force_login(self.student)
        self.assertContains(
            self.client.get(f"/text/messages/{t.pk}/"), "Plain &lt;b&gt;reply&lt;/b&gt;"
        )
        self.assertFalse(Message.objects.filter(seen=False).exists())

    def test_public_pages_and_audit_has_no_message_text(self):
        self.assertEqual(self.client.get("/privacy/").status_code, 302)
        self.assertContains(invited().get("/privacy/"), "Privacy notice")
        self.assertContains(self.client.get("/"), "Sign in")
        self.assertEqual(self.client.get("/nothing-here/").status_code, 404)
        self.assertEqual(
            self.client.post("/demo/", {"role": "student"}).status_code, 404
        )
        self.post(
            self.student, "ask", book=self.b.pk, section=0, message="Secret words"
        )
        self.post(self.t, "rotate", course=self.c.pk)
        self.assertTrue(AuditEvent.objects.filter(action="join_code_changed").exists())
        self.assertFalse(AuditEvent.objects.filter(detail__contains="Secret").exists())

    def test_demo_sandboxes_are_private(self):
        with self.settings(DEMO=True):
            a, b = Client(), Client()
            self.assertContains(a.get("/"), "Enter as a student")
            self.assertRedirects(
                a.post("/demo/", {"role": "student"}),
                "/",
                fetch_redirect_response=False,
            )
            b.post("/demo/", {"role": "lecturer"})
            mine = a.get("/api/state/").json()
            self.assertEqual(mine["me"]["name"], "Amina Yusuf")
            self.assertEqual(len(mine["books"]), 5)
            self.assertTrue(mine["me"]["demo"])
            book = mine["books"][0]["id"]
            thread = a.post(
                "/api/ask/",
                {"book": book, "section": 0, "message": "Only for my class"},
                content_type="application/json",
            ).json()["thread"]
            theirs = b.get("/api/state/").json()
            self.assertEqual(theirs["me"]["role"], "lecturer")
            self.assertNotIn(thread, [t["id"] for t in theirs["threads"]])
            self.assertEqual(b.get(f"/api/thread/{thread}/").status_code, 404)
            # The same visitor changes role inside the same class.
            a.post("/demo/", {"role": "lecturer"})
            self.assertIn(
                thread, [t["id"] for t in a.get("/api/state/").json()["threads"]]
            )
            self.assertEqual(a.get("/password/").status_code, 404)
            self.assertFalse(Person.objects.filter(is_superuser=True).exists())
            # Classes older than a day are removed when the next visitor arrives.
            AuditEvent.objects.filter(action="demo_started").update(
                when=timezone.now() - timedelta(hours=25)
            )
            Client().post("/demo/", {"role": "student"})
            self.assertEqual(
                Institution.objects.filter(name__contains="demo").count(), 1
            )
            self.assertEqual(a.get("/api/state/").status_code, 401)

    def test_one_published_address(self):
        host = "www.learn.newsoftplc.net"
        with self.settings(
            SITE_HOST=host,
            SITE_ALIAS=host[4:],
            ALLOWED_HOSTS=[host, host[4:]],
            LIVE=True,
        ):
            ok = self.client.get("/health/", HTTP_HOST=host)
            self.assertEqual(ok.status_code, 200)
            self.assertEqual(ok["Cross-Origin-Resource-Policy"], "same-origin")
            self.assertNotIn("Access-Control-Allow-Origin", ok)
            moved = self.client.get("/text/?a=1", HTTP_HOST=host[4:])
            self.assertEqual(moved.status_code, 301)
            self.assertEqual(moved["Location"], f"https://{host}/text/?a=1")
            for other in ("learn.newsoftplc.com", "example.replit.app", "10.0.0.7"):
                self.assertEqual(
                    self.client.get("/health/", HTTP_HOST=other).status_code, 400
                )
            spec = self.client.get("/api/openapi.json", HTTP_HOST=host).json()
            self.assertEqual(spec["servers"], [{"url": "https://" + host}])
            self.assertIn("/api/state/", spec["paths"])

    def test_invitation_only(self):
        from django.core import mail

        from .models import Invitation

        # A lecturer invites a student to a course; nobody else can.
        for u in self.student, self.t2:
            self.assertEqual(
                self.post(u, "invite", course=self.c.pk, name="X").status_code, 404
            )
        self.assertEqual(self.post(self.t, "invite", course=self.c.pk).status_code, 400)
        with self.settings(EMAIL_HOST="mail.example"):
            r = self.post(
                self.t,
                "invite",
                course=self.c.pk,
                name="Halima Sani",
                email="halima@example.edu.ng",
                student_id="pol/2026/017",
            ).json()
        self.assertTrue(r["emailed"])
        self.assertIn(r["link"], mail.outbox[0].body)
        path = "/" + r["link"].split("/", 3)[3]
        token = path.split("/")[2]
        # Only a hash of the link is stored.
        self.assertFalse(Invitation.objects.filter(digest=token).exists())
        self.client.force_login(self.t)
        roster = self.client.get(f"/api/roster/{self.c.pk}/").json()
        self.assertEqual(roster["invited"][0]["name"], "Halima Sani")
        # There is no sign-up without a valid link.
        anon = Client()
        self.assertEqual(anon.get("/invite/not-a-real-link/").status_code, 404)
        self.assertContains(anon.get(path), "POL 101")
        weak = anon.post(
            path,
            {
                "first_name": "Halima",
                "last_name": "Sani",
                "username": "halima",
                "registration": "POL/2026/017",
                "password1": "short",
                "password2": "short",
            },
        )
        self.assertEqual(weak.status_code, 200)
        self.assertFalse(Person.objects.filter(username="halima").exists())
        done = anon.post(
            path,
            {
                "first_name": "Halima",
                "last_name": "Sani",
                "username": "halima",
                "registration": "pol/2026/017",
                "password1": "a quiet reading room 9",
                "password2": "a quiet reading room 9",
            },
        )
        self.assertRedirects(done, "/", fetch_redirect_response=False)
        halima = Person.objects.get(username="halima")
        self.assertEqual((halima.role, halima.institution), ("student", self.uni))
        self.assertFalse(halima.is_staff or halima.is_superuser)
        self.assertIn(halima, self.c.students.all())
        # The number is stored in capitals, and the account waits for activation.
        self.assertEqual(halima.student_id, "POL/2026/017")
        self.assertEqual(halima.email, "halima@example.edu.ng")
        self.assertFalse(halima.activated)
        self.assertEqual(anon.get("/api/state/").status_code, 403)
        self.assertContains(anon.get("/"), "Waiting for activation", status_code=403)
        Person.objects.filter(pk=halima.pk).update(activated=True)
        self.assertEqual(len(anon.get("/api/state/").json()["books"]), 1)
        # The link works once.
        self.assertEqual(Client().get(path).status_code, 404)
        # Cancelled and expired invitations stop working.
        link = self.post(
            self.t, "invite", course=self.c.pk, name="Late",
            email="late@example.edu.ng", student_id="POL/2026/099",
        ).json()["link"]
        path = "/" + link.split("/", 3)[3]
        invite = Invitation.objects.get(name="Late")
        self.assertEqual(
            self.post(self.t2, "uninvite", invitation=invite.pk).status_code, 404
        )
        self.assertEqual(
            self.post(self.t, "uninvite", invitation=invite.pk).status_code, 200
        )
        self.assertEqual(Client().get(path).status_code, 404)
        invite, token = Invitation.issue(
            role="lecturer",
            institution=self.uni,
            expires=timezone.now() - timedelta(minutes=1),
        )
        self.assertEqual(Client().get(f"/invite/{token}/").status_code, 404)
        with self.settings(DEMO=True):
            invite, token = Invitation.issue(role="lecturer", institution=self.uni)
            self.assertEqual(Client().get(f"/invite/{token}/").status_code, 404)

    def test_administrators_invite_lecturers_and_first_admin(self):
        from io import StringIO

        from django.core.management import call_command

        from .models import Invitation

        Person.objects.filter(is_superuser=True).delete()
        out = StringIO()
        call_command("invite", role="admin", first_admin=True, stdout=out)
        path = "/invite/" + out.getvalue().split("/invite/")[1].split("/")[0] + "/"
        again = StringIO()
        call_command("invite", role="admin", first_admin=True, stdout=again)
        self.assertEqual(again.getvalue(), "")
        c = Client()
        c.post(
            path,
            {
                "first_name": "Site",
                "last_name": "Owner",
                "username": "owner",
                "email": "owner@example.com",
                "password1": "the first key to the door 1",
                "password2": "the first key to the door 1",
            },
        )
        owner = Person.objects.get(username="owner")
        self.assertTrue(owner.is_superuser and owner.is_staff)
        r = c.post(
            "/admin/classroom/invitation/add/",
            {
                "role": "lecturer",
                "institution": self.uni.pk,
                "name": "Dr New",
                "email": "",
                "_save": "Save",
            },
            follow=True,
        )
        text = r.content.decode()
        self.assertIn("/invite/", text)
        token = text.split("/invite/")[1].split("/")[0]
        lecturer = Client()
        lecturer.post(
            f"/invite/{token}/",
            {
                "first_name": "Ngozi",
                "last_name": "New",
                "username": "dr-new",
                "email": "dr-new@example.com",
                "password1": "lecture notes in order 7",
                "password2": "lecture notes in order 7",
            },
        )
        new = Person.objects.get(username="dr-new")
        self.assertEqual((new.role, new.institution), ("lecturer", self.uni))
        self.assertFalse(new.is_superuser)
        self.assertEqual(Invitation.objects.get(name="Dr New").state, "accepted")
