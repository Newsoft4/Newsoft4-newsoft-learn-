"""The chain of invitations: platform administrator, institution, faculty,
department, student list, lecturers."""

import re

from django.core.cache import cache
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.test import Client, TestCase
from io import StringIO

from .models import Course, Department, Faculty, Institution, Invitation, Person

PASSWORD = "a private sentence 4 me"


def token_of(text):
    return re.search(r"/invite/([\w-]+)/", text).group(1)


def join(token, username, email="", student_id=None):
    """Open an invitation link in a fresh browser and create the account."""
    c = Client()
    page = c.get("/invite/%s/" % token)
    assert page.status_code == 200, page.status_code
    data = {
        "username": username,
        "first_name": username.title(),
        "last_name": "Test",
        "email": email,
        "password1": PASSWORD,
        "password2": PASSWORD,
    }
    if student_id is not None:
        data["registration"] = student_id
    r = c.post("/invite/%s/" % token, data)
    assert r.status_code == 302, r.content.decode()[:3000]
    return c, Person.objects.get(username=username)


class ChainTests(TestCase):
    def setUp(self):
        cache.clear()

    def test_the_whole_chain_from_institution_to_course(self):
        # 1. The platform administrator invites the institution.
        out = StringIO()
        call_command(
            "invite", role="institution", institution="University of Example",
            name="Registrar", email="registrar@example.edu.ng", stdout=out,
        )
        admin, registrar = join(token_of(out.getvalue()), "registrar", "registrar@example.edu.ng")
        self.assertEqual(registrar.role, "institution")
        self.assertRedirects(admin.get("/"), "/institution/")
        self.assertEqual(admin.get("/courses/").status_code, 302)

        # 2. The institution adds a faculty and invites its Dean.
        r = admin.post("/institution/", {"do": "add", "add-name": "Faculty of Science"})
        self.assertRedirects(r, "/institution/")
        r = admin.post("/institution/", {"do": "add", "add-name": "faculty of science"})
        self.assertEqual(r.status_code, 400)
        science = Faculty.objects.get()
        r = admin.post(
            "/institution/",
            {"do": "lead", "lead-unit": science.pk, "lead-name": "Dean One",
             "lead-email": "dean@example.edu.ng"},
        )
        self.assertContains(r, "Invitation created for Dean One")
        d, dean = join(token_of(r.content.decode()), "dean", "dean@example.edu.ng")
        self.assertEqual((dean.role, dean.faculty), ("dean", science))
        self.assertRedirects(d.get("/"), "/faculty/")
        self.assertEqual(d.get("/institution/").status_code, 404)
        self.assertEqual(admin.get("/faculty/").status_code, 404)

        # 3. The Dean adds a department and invites its Head.
        self.assertRedirects(
            d.post("/faculty/", {"do": "add", "add-name": "Physics"}), "/faculty/"
        )
        physics = Department.objects.get()
        self.assertEqual(physics.faculty, science)
        r = d.post(
            "/faculty/",
            {"do": "lead", "lead-unit": physics.pk, "lead-name": "Head One",
             "lead-email": "hod@example.edu.ng"},
        )
        h, hod = join(token_of(r.content.decode()), "hod", "hod@example.edu.ng")
        self.assertEqual((hod.role, hod.department, hod.faculty), ("hod", physics, science))
        self.assertEqual(h.get("/faculty/").status_code, 404)

        # 4. The Head invites a lecturer and uploads the student list.
        r = h.post(
            "/department/",
            {"do": "one", "one-name": "Lecturer One", "one-email": "lec@example.edu.ng"},
        )
        t, lecturer = join(token_of(r.content.decode()), "lec", "lec@example.edu.ng")
        self.assertEqual(lecturer.department, physics)
        listing = (
            "Name, Email, Registration number, Level\n"
            "Amina Bello, amina@example.edu.ng, phy/21/001, 200\n"
            "Chidi Okafor, chidi@example.edu.ng, PHY/21/002, 200\n"
            "Tunde Ade, tunde@example.edu.ng, PHY/22/010, 100\n"
            "No Number, nonumber@example.edu.ng\n"
            "Amina Again, amina2@example.edu.ng, PHY/21/001\n"
            "Bad Email, not-an-email, PHY/21/009\n"
        )
        r = h.post(
            "/department/",
            {"do": "students", "sm-people": "",
             "sm-file": SimpleUploadedFile("list.csv", listing.encode())},
        )
        self.assertContains(r, "3 students added to the list")
        self.assertContains(r, "3 lines skipped")
        links = dict(
            re.findall(r"<td>(PHY/\d+/\d+)</td><td><code class=\"linkbox\">[^<]*/invite/([\w-]+)/", r.content.decode())
        )
        self.assertEqual(sorted(links), ["PHY/21/001", "PHY/21/002", "PHY/22/010"])
        self.assertContains(h.get("/department/?format=students"), "Invited, not yet registered")

        # 5. One student registers before the lecturer picks the class.
        a, amina = join(links["PHY/21/001"], "amina", "amina@example.edu.ng", "PHY/21/001")
        self.assertTrue(amina.activated)
        self.assertEqual((amina.department, amina.level, amina.activated_by), (physics, "200", hod))
        self.assertEqual(a.get("/courses/").status_code, 200)

        # 6. The lecturer creates a course and adds students from the list.
        course = Course.objects.create(
            institution=lecturer.institution, department=physics, lecturer=lecturer,
            code="PHY 201", title="Mechanics",
        )
        page = t.get("/c/%d/register/?level=200" % course.pk)
        self.assertContains(page, "Amina Test")
        self.assertContains(page, "Chidi Okafor")
        self.assertNotContains(page, "Tunde Ade")
        chidi = Invitation.objects.get(student_id="PHY/21/002")
        r = t.post(
            "/c/%d/register/" % course.pk,
            {"do": "enrol", "student": [amina.pk], "invitation": [chidi.pk]},
            follow=True,
        )
        self.assertContains(r, "2 students added to PHY 201")
        self.assertIn(amina, course.students.all())
        self.assertContains(a.get("/courses/"), "PHY 201")
        self.assertContains(r, "Chidi Okafor")  # listed as invited, not yet registered

        # 7. The second student registers afterwards and is in the course at once.
        ch, chidi_p = join(links["PHY/21/002"], "chidi", "chidi@example.edu.ng", "PHY/21/002")
        self.assertTrue(chidi_p.activated)
        self.assertIn(chidi_p, course.students.all())
        self.assertContains(ch.get("/courses/"), "PHY 201")

        # The third student is on the list but in no course.
        tu, tunde = join(links["PHY/22/010"], "tunde", "tunde@example.edu.ng", "PHY/22/010")
        self.assertNotContains(tu.get("/courses/"), "PHY 201")
        # The lecturer can remove a student from the course; the account stays.
        t.post("/c/%d/register/" % course.pk, {"do": "remove", "student": amina.pk})
        self.assertNotIn(amina, course.students.all())
        self.assertTrue(Person.objects.filter(pk=amina.pk, activated=True).exists())

        # The institution page counts what now exists.
        page = admin.get("/institution/")
        self.assertContains(page, "Dean Test")
        self.assertEqual(page.context["counts"]["students"], 3)

    def test_a_new_link_for_a_listed_student_keeps_chosen_courses(self):
        uni = Institution.objects.create(name="School B")
        dept = Department.objects.create(institution=uni, name="History")
        mk = lambda n, role: Person.objects.create_user(
            username=n, email=n + "@b.example", password=PASSWORD, role=role,
            institution=uni, department=dept,
        )
        hod, lec = mk("h", "hod"), mk("l", "lecturer")
        course = Course.objects.create(
            institution=uni, department=dept, lecturer=lec, code="HIS 101", title="Sources"
        )
        h = Client(); h.force_login(hod)
        row = {"do": "student", "s1-name": "Ada Obi", "s1-email": "ada@b.example",
               "s1-student_id": "his/1", "s1-level": "100"}
        first = token_of(h.post("/department/", row).content.decode())
        Invitation.objects.get(student_id="HIS/1").courses.add(course)
        second = token_of(h.post("/department/", row).content.decode())
        self.assertEqual(Client().get("/invite/%s/" % first).status_code, 404)
        c, ada = join(second, "ada", "ada@b.example", "HIS/1")
        self.assertIn(ada, course.students.all())
        # An account that exists cannot be listed again.
        r = h.post("/department/", row)
        self.assertContains(r, "already has an account", status_code=400)
        # Another department cannot take the same number while it is waiting.
        other = Department.objects.create(institution=uni, name="Law")
        hod2 = Person.objects.create_user(
            username="h2", email="h2@b.example", password=PASSWORD, role="hod",
            institution=uni, department=other,
        )
        h.post("/department/", dict(row, **{"s1-student_id": "HIS/2", "s1-email": "x@b.example"}))
        h2 = Client(); h2.force_login(hod2)
        r = h2.post("/department/", dict(row, **{"s1-student_id": "HIS/2", "s1-email": "y@b.example"}))
        self.assertContains(r, "already invited elsewhere", status_code=400)
        # A lecturer of another department does not see this list.
        lec2 = Person.objects.create_user(
            username="l2", email="l2@b.example", password=PASSWORD, role="lecturer",
            institution=uni, department=other,
        )
        law = Course.objects.create(
            institution=uni, department=other, lecturer=lec2, code="LAW 1", title="Law"
        )
        t2 = Client(); t2.force_login(lec2)
        self.assertNotContains(t2.get("/c/%d/register/" % law.pk), "Ada")
        r = t2.post("/c/%d/register/" % law.pk, {"do": "enrol", "student": [ada.pk]}, follow=True)
        self.assertContains(r, "Tick at least one student")
        self.assertNotIn(ada, law.students.all())

    def test_manual_for_administrators(self):
        c = Client(); s = c.session; s["invited"] = True; s.save()
        self.assertContains(c.get("/manual/administrators/"), "Head of Department")
        r = c.get("/manual/administrators/download/web/")
        self.assertEqual(r.status_code, 200)
        self.assertIn("attachment", r["Content-Disposition"])
        pdf = c.get("/manual/administrators/download/pdf/")
        self.assertEqual(pdf["Content-Type"], "application/pdf")
        self.assertEqual(Client().get("/manual/administrators/").status_code, 302)
