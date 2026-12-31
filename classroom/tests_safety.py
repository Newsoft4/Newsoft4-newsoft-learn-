from django.core.cache import cache
from django.test import Client, TestCase, override_settings

from .models import Block, Course, Institution, Material, Message, Person, Post, Report, Thread, Topic


class SafetyTests(TestCase):
    def setUp(self):
        cache.clear()
        self.school = Institution.objects.create(name="Safe School")
        self.other = Institution.objects.create(name="Other School")
        def person(name, role="student", school=self.school):
            return Person.objects.create_user(name, name + "@example.com", "a private sentence 4 me", role=role, institution=school)
        self.lecturer, self.ada, self.ben = person("lect", "lecturer"), person("ada"), person("ben")
        self.head, self.head2 = person("head", "institution"), person("head2", "institution", self.other)
        self.stranger = person("stranger", school=self.other)
        self.owner = Person.objects.create_superuser("owner", "o@example.com", "x" * 20)
        self.course = Course.objects.create(institution=self.school, lecturer=self.lecturer, code="SAF 1", title="Safety")
        self.course.students.add(self.ada, self.ben)
        self.topic = Topic.objects.create(course=self.course, author=self.ben, title="Rude title", body="Rude body")
        self.post = Post.objects.create(topic=self.topic, author=self.ben, body="Rude reply")
        self.book = Material.objects.create(course=self.course, title="Book", count=1, sections=[{"heading": "One", "text": "Words"}])
        self.thread = Thread.objects.create(student=self.ada, material=self.book, section=0, topic="One")
        self.message = Message.objects.create(thread=self.thread, author=self.lecturer, text="Rude message")
        self.place = "/c/%d/discussions/%d/" % (self.course.pk, self.topic.pk)

    def by(self, person):
        c = Client()
        c.force_login(person)
        return c

    def test_terms_come_first_and_are_asked_once(self):
        with override_settings(TERMS_GATE=True):
            c = self.by(self.ada)
            for path in ("/", "/courses/", "/text/", self.place):
                self.assertRedirects(c.get(path), "/terms/")
            self.assertEqual(c.get("/api/state/").status_code, 403)
            self.assertEqual(c.post(self.place, {"do": "reply", "body": "Hi"}).status_code, 302)
            self.assertFalse(Post.objects.filter(author=self.ada).exists())
            self.assertEqual(c.post("/terms/").status_code, 400)
            self.assertRedirects(c.post("/terms/", {"accept": "yes"}), "/")
            self.assertEqual(c.get("/courses/").status_code, 200)
            self.assertNotContains(c.get("/terms/"), "Accept and continue")
            with override_settings(TERMS_VERSION="later"):
                self.assertRedirects(c.get("/courses/"), "/terms/")
        self.assertContains(Client().get("/terms/"), "Safety of children")

    def test_report_reaches_the_right_people_only(self):
        c = self.by(self.ada)
        self.assertContains(c.get(self.place), "/report/post/%d/" % self.post.pk)
        for kind, pk in (("topic", self.topic.pk), ("post", self.post.pk), ("message", self.message.pk), ("course", self.course.pk)):
            path = "/report/%s/%d/" % (kind, pk)
            self.assertEqual(c.get(path).status_code, 200, path)
            self.assertEqual(c.post(path, {"about": "content", "reason": "abuse"}).status_code, 302, path)
            self.assertEqual(self.by(self.stranger).get(path).status_code, 404, path)
        self.assertEqual(Report.objects.count(), 4)
        self.assertEqual(self.by(self.ben).get("/report/post/%d/" % self.post.pk).status_code, 404)
        self.assertEqual(self.by(self.ben).get("/report/message/%d/" % self.message.pk).status_code, 404)
        self.assertContains(self.by(self.head).get("/reports/"), "Rude reply")
        self.assertContains(self.by(self.owner).get("/reports/"), "Rude reply")
        self.assertNotContains(self.by(self.head2).get("/reports/"), "Rude")
        for p in (self.ada, self.lecturer):
            self.assertEqual(self.by(p).get("/reports/").status_code, 404)
        one = Report.objects.get(post=self.post)
        self.assertEqual(self.by(self.head2).post("/reports/", {"report": one.pk, "do": "close"}).status_code, 404)

    def test_acting_on_reports(self):
        c, desk = self.by(self.ada), self.by(self.head)
        for kind, pk in (("post", self.post.pk), ("message", self.message.pk), ("topic", self.topic.pk)):
            c.post("/report/%s/%d/" % (kind, pk), {"about": "content", "reason": "hate"})
            self.assertEqual(desk.post("/reports/", {"report": Report.objects.first().pk, "do": "remove"}).status_code, 302)
        page = c.get(self.place).content.decode()
        self.assertNotIn("Rude", page)
        self.message.refresh_from_db()
        self.assertNotIn("Rude", self.message.text)
        self.assertEqual(Report.objects.first().excerpt, "Rude title\n\nRude body")
        c.post("/report/course/%d/" % self.course.pk, {"about": "person", "reason": "other"})
        last = Report.objects.first()
        self.assertEqual(desk.post("/reports/", {"report": last.pk, "do": "remove"}).status_code, 404)
        desk.post("/reports/", {"report": last.pk, "do": "suspend"})
        self.lecturer.refresh_from_db()
        self.assertFalse(self.lecturer.is_active)

    def test_block_hides_posts_and_stops_messages_until_undone(self):
        c = self.by(self.ada)
        self.assertEqual(c.get("/block/post/%d/" % self.post.pk).status_code, 200)
        self.assertFalse(Block.objects.exists())
        c.post("/block/post/%d/" % self.post.pk)
        self.assertNotIn("Rude", c.get(self.place).content.decode())
        self.assertNotContains(c.get("/c/%d/discussions/" % self.course.pk), "Rude")
        self.assertContains(self.by(self.lecturer).get(self.place), "Rude reply")
        c.post("/block/thread/%d/" % self.thread.pk)
        before = Message.objects.count()
        talk = "/text/messages/%d/" % self.thread.pk
        self.assertEqual(self.by(self.lecturer).post(talk, {"message": "Hello"}).status_code, 400)
        self.assertEqual(c.post(talk, {"message": "Hello"}).status_code, 400)
        api = self.by(self.lecturer).post("/api/reply/", {"thread": self.thread.pk, "message": "Hello"}, content_type="application/json")
        self.assertEqual(api.status_code, 400)
        ask = c.post("/text/%d/" % self.book.pk, {"section": "1", "message": "Hello"})
        self.assertEqual(ask.status_code, 400)
        self.assertEqual(Message.objects.count(), before)
        for b in Block.objects.all():
            c.post("/blocked/", {"block": b.pk})
        self.assertEqual(self.by(self.lecturer).post(talk, {"message": "Hello"}).status_code, 302)
        self.assertEqual(self.by(self.stranger).post("/block/post/%d/" % self.post.pk).status_code, 404)
