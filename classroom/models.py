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


class Institution(models.Model):
    name = models.CharField(max_length=180, unique=True)

    def __str__(self):
        return self.name


class Person(AbstractUser):
    role = models.CharField(
        choices=[("student", "Student"), ("lecturer", "Lecturer")],
        max_length=12,
        default="student",
    )
    institution = models.ForeignKey(
        Institution, on_delete=models.PROTECT, null=True, blank=True
    )
    must_change = models.BooleanField(
        "must change password",
        default=False,
        help_text="The person must choose a new password before using the app.",
    )

    @property
    def label(self):
        return self.get_full_name() or self.username

    def clean(self):
        super().clean()
        if not self.institution_id and not self.is_superuser:
            raise ValidationError(
                "Choose an institution for each teaching or student account."
            )


class Course(models.Model):
    institution = models.ForeignKey(Institution, on_delete=models.PROTECT)
    lecturer = models.ForeignKey(
        Person, on_delete=models.PROTECT, related_name="teaching"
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
        ("admin", "Administrator"),
    ]
    DAYS = 14

    digest = models.CharField(max_length=64, unique=True, editable=False)
    role = models.CharField(max_length=10, choices=ROLES, default="student")
    institution = models.ForeignKey(
        Institution, null=True, blank=True, on_delete=models.CASCADE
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
            self.institution = self.course = None
        elif self.course_id:
            if self.role != "student":
                raise ValidationError("Only a student invitation can name a course.")
            self.institution_id = self.course.institution_id
        elif not self.institution_id:
            raise ValidationError("Choose the institution for this invitation.")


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
