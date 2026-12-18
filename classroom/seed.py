"""Fictional sample class used by the training command and the public demo."""

from .examples import answer, question, samples
from .models import Course, Institution, Material, Message, Person, Progress, Thread


def sample_class(name, suffix="", password=None, report=None):
    """Create one institution with a student, lecturers and five readings.

    Without a password the accounts cannot sign in with a password at all.
    """
    org = Institution.objects.create(name=name)

    def person(username, full, role):
        first, last = full.rsplit(" ", 1)
        secret = password(username) if password else None
        p = Person(
            username=username + suffix,
            first_name=first,
            last_name=last,
            role=role,
            institution=org,
        )
        if secret:
            p.set_password(secret)
        else:
            p.set_unusable_password()
        p.save()
        if report and secret:
            report(p.username, secret)
        return p

    student = person("amina", "Amina Yusuf", "student")
    courses = {}
    for i, (code, title, lecturer, reading, parts) in enumerate(samples):
        if code not in courses:
            teacher = person("teacher" + str(i + 1), lecturer, "lecturer")
            courses[code] = Course.objects.create(
                code=code, title=title, lecturer=teacher, institution=org
            )
            courses[code].students.add(student)
        b = Material.objects.create(
            course=courses[code],
            title=reading,
            count=len(parts),
            sections=[dict(heading=h, text=p) for h, p in parts],
        )
        if i == 0:
            Progress.objects.create(student=student, material=b, section=2, bookmark=2)
            t = Thread.objects.create(
                student=student, material=b, section=2, topic=parts[2][0]
            )
            Message.objects.create(thread=t, author=student, text=question, seen=True)
            Message.objects.create(thread=t, author=teacher, text=answer)
    return org
