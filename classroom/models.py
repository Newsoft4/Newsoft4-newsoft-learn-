import re
import secrets

import hashlib
from datetime import timedelta

from django.contrib.auth.models import AbstractUser
from django.contrib.auth.signals import user_logged_in
from django.core.exceptions import ValidationError
from django.db import models
from django.dispatch import receiver
from django.utils import timezone


def invitation():
    return secrets.token_hex(6).upper()


def clean_id(value):
    """A registration number as stored: capitals, single spaces."""
    return re.sub(r"\s+", " ", str(value or "").strip()).upper()[:40]


YEAR = timedelta(days=365)


def one_year():
    return timezone.localdate() + YEAR


class Institution(models.Model):
    name = models.CharField(max_length=180, unique=True)
    kind = models.CharField(
        "type of institution",
        max_length=14,
        default="university",
        choices=[
            ("university", "University"),
            ("polytechnic", "Polytechnic"),
            ("monotechnic", "Monotechnic or specialised institution"),
            ("education", "College of Education"),
            ("health", "College of Health, Nursing or Midwifery"),
            ("other", "Other tertiary institution"),
        ],
    )
    subscription_started = models.DateField(default=timezone.localdate)
    subscription_ends = models.DateField(
        default=one_year,
        help_text="The last day of the current subscription year.",
    )
    auto_renew = models.BooleanField(
        "renew automatically each year",
        default=True,
        help_text="When on, a new 365-day year starts by itself when this one "
        "ends. When off, the institution's people cannot sign in after the "
        "last day until it is renewed. Nothing is deleted.",
    )

    renewal_noticed = models.DateField(null=True, blank=True, editable=False)

    NOTICE_DAYS = 90

    @property
    def days_left(self):
        return (self.subscription_ends - timezone.localdate()).days

    @classmethod
    def ending_soon(cls):
        """Institutions whose year ends within 90 days, or has ended."""
        limit = timezone.localdate() + timedelta(days=cls.NOTICE_DAYS)
        return cls.objects.filter(subscription_ends__lte=limit).order_by(
            "subscription_ends"
        )

    def current(self):
        """Whether the subscription is in force today. A year that has ended
        renews itself here when automatic renewal is on."""
        today = timezone.localdate()
        if self.subscription_ends >= today:
            return True
        if not self.auto_renew:
            return False
        while self.subscription_ends < today:
            self.subscription_started = self.subscription_ends + timedelta(days=1)
            self.subscription_ends = self.subscription_ends + YEAR
        self.renewal_noticed = None
        self.save(
            update_fields=["subscription_started", "subscription_ends", "renewal_noticed"]
        )
        AuditEvent.objects.create(
            institution=self,
            action="subscription_renewed",
            detail="to %s" % self.subscription_ends.isoformat(),
        )
        return True

    @property
    def status(self):
        if self.subscription_ends >= timezone.localdate():
            return "Active"
        return "Renews at next sign-in" if self.auto_renew else "Paused"

    def __str__(self):
        return self.name


class Faculty(models.Model):
    """A faculty, school or college inside an institution, led by a Dean."""

    institution = models.ForeignKey(Institution, on_delete=models.PROTECT)
    name = models.CharField(max_length=150)

    class Meta:
        verbose_name_plural = "faculties"
        ordering = ["name"]
        constraints = [
            models.UniqueConstraint(
                fields=["institution", "name"], name="unique_faculty"
            )
        ]

    def __str__(self):
        return self.name


class Department(models.Model):
    institution = models.ForeignKey(Institution, on_delete=models.PROTECT)
    faculty = models.ForeignKey(
        Faculty, on_delete=models.PROTECT, null=True, blank=True
    )
    name = models.CharField(max_length=150)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["institution", "name"], name="unique_department"
            )
        ]

    def __str__(self):
        return self.name


class Person(AbstractUser):
    role = models.CharField(
        choices=[
            ("student", "Student"),
            ("lecturer", "Lecturer"),
            ("hod", "Head of Department"),
            ("dean", "Dean of Faculty"),
            ("institution", "Institution administrator"),
        ],
        max_length=12,
        default="student",
    )
    institution = models.ForeignKey(
        Institution, on_delete=models.PROTECT, null=True, blank=True
    )
    faculty = models.ForeignKey(
        Faculty, on_delete=models.PROTECT, null=True, blank=True
    )
    department = models.ForeignKey(
        Department, on_delete=models.PROTECT, null=True, blank=True
    )
    level = models.CharField(
        "level or year of study", max_length=20, blank=True
    )

    # People who manage rather than teach or study, and the page each works from.
    DESKS = {
        "hod": "/department/",
        "dean": "/faculty/",
        "institution": "/institution/",
    }

    @property
    def desk(self):
        return self.DESKS.get(self.role, "")
    must_change = models.BooleanField(
        "must change password",
        default=False,
        help_text="The person must choose a new password before using the app.",
    )
    student_id = models.CharField(
        "student registration number", max_length=40, blank=True
    )
    activated = models.BooleanField(
        default=True,
        help_text="A student invited by a lecturer waits here until the lecturer "
        "or the Head of Department activates the account.",
    )
    activated_by = models.ForeignKey(
        "self", null=True, blank=True, on_delete=models.SET_NULL, related_name="+",
        editable=False,
    )
    activated_at = models.DateTimeField(null=True, blank=True, editable=False)
    terms_version = models.CharField(max_length=20, blank=True, editable=False)
    terms_at = models.DateTimeField(null=True, blank=True, editable=False)

    class Meta(AbstractUser.Meta):
        constraints = [
            models.UniqueConstraint(
                fields=["institution", "student_id"],
                condition=~models.Q(student_id=""),
                name="one_student_id_in_institution",
            )
        ]

    @property
    def label(self):
        return self.get_full_name() or self.username

    def save(self, *args, **kwargs):
        self.student_id = clean_id(self.student_id)
        super().save(*args, **kwargs)

    def clean(self):
        super().clean()
        if not self.institution_id and not self.is_superuser:
            raise ValidationError(
                "Choose an institution for each teaching or student account."
            )
        if self.role == "hod" and not self.department_id:
            raise ValidationError("Choose the department this person heads.")
        if self.department_id and (
            self.department.institution_id != self.institution_id
        ):
            raise ValidationError("The department belongs to another institution.")


class Course(models.Model):
    institution = models.ForeignKey(Institution, on_delete=models.PROTECT)
    lecturer = models.ForeignKey(
        Person, on_delete=models.PROTECT, related_name="teaching"
    )
    department = models.ForeignKey(
        Department, on_delete=models.SET_NULL, null=True, blank=True
    )
    students = models.ManyToManyField(Person, related_name="enrolled", blank=True)
    code = models.CharField(max_length=20)
    title = models.CharField(max_length=150)
    invite = models.CharField(max_length=12, unique=True, default=invitation)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["lecturer", "institution", "code"], name="teacher_course_code"
            )
        ]

    def __str__(self):
        return self.code + " · " + self.title


class Material(models.Model):
    course = models.ForeignKey(Course, on_delete=models.CASCADE)
    title = models.CharField(max_length=150)
    sections = models.JSONField()
    count = models.PositiveIntegerField()
    withdrawn = models.BooleanField(default=False)
    published = models.DateTimeField(auto_now_add=True)
    revised = models.DateTimeField(null=True, blank=True)

    def __str__(self):
        return self.title


class Progress(models.Model):
    student = models.ForeignKey(Person, on_delete=models.CASCADE)
    material = models.ForeignKey(Material, on_delete=models.CASCADE)
    section = models.PositiveIntegerField(default=0)
    bookmark = models.PositiveIntegerField(null=True)
    finished = models.BooleanField(default=False)
    touched = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["student", "material"], name="one_reading_position"
            )
        ]


class Thread(models.Model):
    student = models.ForeignKey(Person, on_delete=models.CASCADE)
    material = models.ForeignKey(Material, on_delete=models.CASCADE)
    section = models.PositiveIntegerField()
    topic = models.CharField(max_length=180)


class Message(models.Model):
    thread = models.ForeignKey(
        Thread, on_delete=models.CASCADE, related_name="messages"
    )
    author = models.ForeignKey(Person, on_delete=models.CASCADE)
    text = models.TextField()
    sent = models.DateTimeField(auto_now_add=True)
    seen = models.BooleanField(default=False)

    class Meta:
        ordering = ["id"]


class AuditEvent(models.Model):
    """Security and access events. Never stores message or reading text."""

    when = models.DateTimeField(auto_now_add=True, db_index=True)
    actor = models.ForeignKey(
        Person, null=True, on_delete=models.SET_NULL, related_name="+"
    )
    institution = models.ForeignKey(Institution, null=True, on_delete=models.SET_NULL)
    action = models.CharField(max_length=40)
    detail = models.CharField(max_length=200, blank=True)

    class Meta:
        ordering = ["-id"]

    def __str__(self):
        return self.action


class Invitation(models.Model):
    """The only way into the platform. Single use, and only a hash is stored."""

    ROLES = [
        ("student", "Student"),
        ("lecturer", "Lecturer"),
        ("hod", "Head of Department"),
        ("dean", "Dean of Faculty"),
        ("institution", "Institution administrator"),
        ("admin", "Administrator"),
    ]
    DAYS = 14

    digest = models.CharField(max_length=64, unique=True, editable=False)
    role = models.CharField(max_length=12, choices=ROLES, default="student")
    institution = models.ForeignKey(
        Institution, null=True, blank=True, on_delete=models.CASCADE
    )
    faculty = models.ForeignKey(
        Faculty,
        null=True,
        blank=True,
        on_delete=models.CASCADE,
        help_text="Required for a Dean of Faculty.",
    )
    department = models.ForeignKey(
        Department,
        null=True,
        blank=True,
        on_delete=models.CASCADE,
        help_text="Required for a Head of Department. Optional for a lecturer "
        "or a student.",
    )
    level = models.CharField("level or year of study", max_length=20, blank=True)
    courses = models.ManyToManyField(
        Course,
        blank=True,
        related_name="pending_invitations",
        help_text="Courses a student joins on registering, chosen by lecturers "
        "from the department's student list.",
    )
    course = models.ForeignKey(
        Course,
        null=True,
        blank=True,
        on_delete=models.CASCADE,
        help_text="Optional. A student joins this course on accepting.",
    )
    name = models.CharField("invited person", max_length=120, blank=True)
    email = models.EmailField(blank=True)
    student_id = models.CharField(
        "student registration number",
        max_length=40,
        blank=True,
        help_text="The student must type the same number to create the account.",
    )
    created_by = models.ForeignKey(
        Person, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    created = models.DateTimeField(auto_now_add=True)
    expires = models.DateTimeField()
    used_at = models.DateTimeField(null=True, blank=True)
    used_by = models.ForeignKey(
        Person, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    revoked = models.BooleanField(default=False)

    class Meta:
        ordering = ["-id"]

    def __str__(self):
        return "%s invitation for %s" % (
            self.role,
            self.name or self.email or "a person",
        )

    @staticmethod
    def hash(token):
        return hashlib.sha256(token.encode("utf-8")).hexdigest()

    @classmethod
    def issue(cls, **fields):
        """Create an invitation and return it with its one-time token."""
        token = secrets.token_urlsafe(32)
        fields.setdefault("expires", timezone.now() + timedelta(days=cls.DAYS))
        return cls.objects.create(digest=cls.hash(token), **fields), token

    @classmethod
    def find(cls, token):
        return cls.objects.filter(
            digest=cls.hash(token),
            used_at=None,
            revoked=False,
            expires__gt=timezone.now(),
        ).first()

    @property
    def state(self):
        if self.used_at:
            return "accepted"
        if self.revoked:
            return "cancelled"
        return "expired" if self.expires <= timezone.now() else "waiting"

    def clean(self):
        if self.role == "admin":
            self.institution = self.course = self.department = self.faculty = None
            return
        if self.role == "institution":
            self.course = self.department = self.faculty = None
        if self.role == "dean":
            if not self.faculty_id:
                raise ValidationError("Choose the faculty this person will lead.")
            self.course = self.department = None
            self.institution_id = self.faculty.institution_id
        elif self.role != "institution":
            self.faculty = None
        if self.role == "hod" and not self.department_id:
            raise ValidationError("Choose the department this person will head.")
        if self.department_id:
            self.institution_id = self.department.institution_id
        if self.course_id:
            if self.role != "student":
                raise ValidationError("Only a student invitation can name a course.")
            self.institution_id = self.course.institution_id
        elif not self.institution_id:
            raise ValidationError("Choose the institution for this invitation.")


# ---- Course tools: announcements, videos, live classes, discussions, work


def _stored(folder, filename):
    """A private random name for every upload. The original name is not kept."""
    ending = filename.rsplit(".", 1)[-1].lower() if "." in filename else "bin"
    return "%s/%s.%s" % (folder, secrets.token_hex(16), ending[:8])


def video_file(instance, filename):
    return _stored("videos", filename)


def caption_file(instance, filename):
    return _stored("captions", filename)


def work_file(instance, filename):
    return _stored("work", filename)


def book_file(instance, filename):
    return _stored("books", filename)


def room():
    return "learn-" + secrets.token_hex(10)


class Resource(models.Model):
    """A free book or a free collection in the Free books library."""

    KINDS = [
        ("book", "Book"),
        ("collection", "Collection of free books"),
        ("audio", "Audiobooks"),
        ("journals", "Journals and research"),
        ("courses", "Course materials"),
    ]
    title = models.CharField(max_length=180)
    author = models.CharField("author or publisher", max_length=180, blank=True)
    kind = models.CharField(max_length=12, choices=KINDS, default="book")
    subject = models.CharField(max_length=120, blank=True)
    about = models.TextField("what it offers", max_length=2000)
    formats = models.CharField(
        max_length=200,
        blank=True,
        help_text="For example: web pages, PDF, EPUB, plain text, MP3 audio.",
    )
    licence = models.CharField(
        "why it is free to share",
        max_length=200,
        help_text="For example: public domain, Creative Commons Attribution, "
        "or free for educational use.",
    )
    link = models.URLField(max_length=500, blank=True)
    file = models.FileField(upload_to=book_file, blank=True)
    institution = models.ForeignKey(
        Institution,
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        help_text="Leave empty to show it to every institution.",
    )
    added_by = models.ForeignKey(
        "Person", on_delete=models.SET_NULL, null=True, blank=True, editable=False
    )
    withdrawn = models.BooleanField("hidden", default=False)
    created = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["title"]
        verbose_name = "free book or collection"
        verbose_name_plural = "free books and collections"

    def __str__(self):
        return self.title

    def clean(self):
        if bool(self.link) == bool(self.file):
            raise ValidationError("Give either a link or a file, not both.")
        if self.link and not self.link.startswith("https://"):
            raise ValidationError({"link": "Use a link that starts with https://"})


class Announcement(models.Model):
    course = models.ForeignKey(Course, on_delete=models.CASCADE)
    author = models.ForeignKey(Person, on_delete=models.PROTECT, related_name="+")
    title = models.CharField(max_length=150)
    body = models.TextField(max_length=5000)
    created = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-id"]


class Video(models.Model):
    course = models.ForeignKey(Course, on_delete=models.CASCADE)
    title = models.CharField(max_length=150)
    about = models.TextField("what the recording covers", max_length=2000, blank=True)
    file = models.FileField(upload_to=video_file, blank=True)
    link = models.URLField("link to the recording", max_length=500, blank=True)
    captions = models.FileField(upload_to=caption_file, blank=True)
    transcript = models.TextField(max_length=120000)
    withdrawn = models.BooleanField(default=False)
    created = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-id"]


class LiveClass(models.Model):
    course = models.ForeignKey(Course, on_delete=models.CASCADE)
    title = models.CharField(max_length=150)
    starts = models.DateTimeField()
    minutes = models.PositiveSmallIntegerField(default=60)
    room = models.CharField(max_length=40, unique=True, default=room)
    link = models.URLField("other meeting link", max_length=500, blank=True)
    notes = models.TextField(max_length=2000, blank=True)
    cancelled = models.BooleanField(default=False)
    created = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["starts"]

    @property
    def ends(self):
        return self.starts + timedelta(minutes=self.minutes)

    @property
    def state(self):
        now = timezone.now()
        if self.cancelled:
            return "cancelled"
        if now < self.starts - timedelta(minutes=15):
            return "upcoming"
        return "open" if now <= self.ends + timedelta(minutes=30) else "ended"


class Attendance(models.Model):
    live = models.ForeignKey(LiveClass, on_delete=models.CASCADE)
    student = models.ForeignKey(Person, on_delete=models.CASCADE, related_name="+")
    present = models.BooleanField(default=False)
    joined = models.DateTimeField(null=True, blank=True)
    # Seen by the lecturer of the course only, never by other students.
    reason = models.TextField(max_length=1000, blank=True)
    reason_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["live", "student"], name="one_attendance")
        ]


class Topic(models.Model):
    course = models.ForeignKey(Course, on_delete=models.CASCADE)
    author = models.ForeignKey(Person, on_delete=models.PROTECT, related_name="+")
    title = models.CharField(max_length=150)
    body = models.TextField(max_length=5000)
    pinned = models.BooleanField(default=False)
    closed = models.BooleanField(default=False)
    created = models.DateTimeField(auto_now_add=True)
    active = models.DateTimeField(default=timezone.now)

    class Meta:
        ordering = ["-pinned", "-active"]


class Post(models.Model):
    topic = models.ForeignKey(Topic, on_delete=models.CASCADE, related_name="posts")
    author = models.ForeignKey(Person, on_delete=models.PROTECT, related_name="+")
    body = models.TextField(max_length=5000)
    removed = models.BooleanField(default=False)
    created = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["id"]


class Assignment(models.Model):
    course = models.ForeignKey(Course, on_delete=models.CASCADE)
    title = models.CharField(max_length=150)
    instructions = models.TextField(max_length=10000)
    due = models.DateTimeField()
    points = models.PositiveSmallIntegerField("marks available", default=100)
    student_check = models.BooleanField(
        "students may check similarity before handing in", default=True
    )
    created = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["due"]


class Submission(models.Model):
    assignment = models.ForeignKey(Assignment, on_delete=models.CASCADE)
    student = models.ForeignKey(Person, on_delete=models.CASCADE, related_name="+")
    text = models.TextField(max_length=30000, blank=True)
    file = models.FileField(upload_to=work_file, blank=True)
    filename = models.CharField(max_length=120, blank=True)
    # Text taken from an attached TXT, DOCX or PDF, for the similarity check.
    extracted = models.TextField(blank=True, editable=False)
    submitted = models.DateTimeField(default=timezone.now)
    grade = models.DecimalField(max_digits=6, decimal_places=1, null=True, blank=True)
    feedback = models.TextField(max_length=5000, blank=True)
    graded_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["assignment", "student"], name="one_submission"
            )
        ]

    @property
    def late(self):
        return self.submitted > self.assignment.due


class SimilarityCheck(models.Model):
    """One use of the similarity check by a student before handing in."""

    assignment = models.ForeignKey(Assignment, on_delete=models.CASCADE)
    student = models.ForeignKey(Person, on_delete=models.CASCADE, related_name="+")
    words = models.PositiveIntegerField()
    percent = models.PositiveSmallIntegerField()
    created = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["id"]


def audit(user, action, detail=""):
    AuditEvent.objects.create(
        actor=user if getattr(user, "pk", None) else None,
        institution_id=getattr(user, "institution_id", None),
        action=action,
        detail=str(detail)[:200],
    )


@receiver(user_logged_in)
def _signed_in(sender, user, **kwargs):
    audit(user, "signed_in")


class Block(models.Model):
    """One person chose not to see or hear from another."""

    owner = models.ForeignKey(Person, on_delete=models.CASCADE, related_name="blocks")
    person = models.ForeignKey(Person, on_delete=models.CASCADE, related_name="+")
    created = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-id"]
        constraints = [
            models.UniqueConstraint(fields=["owner", "person"], name="one_block")
        ]


class Report(models.Model):
    """Content or behaviour that a person asked the operators to look at. The
    reported words are copied here, so that they can be judged after a change."""

    REASONS = [
        ("abuse", "Bullying, harassment or threats"),
        ("hate", "Hatred against a person or group"),
        ("sexual", "Sexual content or unwanted sexual attention"),
        ("child", "Sexual abuse or exploitation of a child"),
        ("harm", "Violence, self-harm or danger to someone"),
        ("private", "Private information shared without permission"),
        ("illegal", "Fraud, spam or something illegal"),
        ("other", "Something else"),
    ]
    ABOUT = [("content", "What was written"), ("person", "How this person behaves")]
    institution = models.ForeignKey(Institution, on_delete=models.CASCADE)
    course = models.ForeignKey(Course, null=True, on_delete=models.SET_NULL)
    reporter = models.ForeignKey(
        Person, null=True, on_delete=models.SET_NULL, related_name="+"
    )
    person = models.ForeignKey(
        Person, null=True, on_delete=models.SET_NULL, related_name="+"
    )
    about = models.CharField(max_length=10, choices=ABOUT, default="content")
    reason = models.CharField(max_length=10, choices=REASONS)
    note = models.TextField(max_length=2000, blank=True)
    excerpt = models.TextField(blank=True)
    topic = models.ForeignKey(Topic, null=True, on_delete=models.SET_NULL)
    post = models.ForeignKey(Post, null=True, on_delete=models.SET_NULL)
    message = models.ForeignKey(Message, null=True, on_delete=models.SET_NULL)
    created = models.DateTimeField(auto_now_add=True)
    closed = models.DateTimeField(null=True, blank=True)
    closed_by = models.ForeignKey(
        Person, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    outcome = models.CharField(max_length=80, blank=True)

    class Meta:
        ordering = ["-id"]
