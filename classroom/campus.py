"""Course tools and the Head of Department pages.

Every page here is plain server-rendered HTML with ordinary forms, so it works
with a screen reader, a keyboard, a braille display or a low-data connection,
with or without scripting. Access is decided on every request from the
signed-in person's role, institution and course membership.
"""

import csv
import io
import json
import re
from datetime import datetime, timedelta
from decimal import Decimal
from functools import wraps
from pathlib import Path
from urllib.parse import quote

from django import forms
from django.conf import settings
from django.contrib import messages
from django.contrib.auth.backends import ModelBackend
from django.contrib.auth.decorators import login_required
from django.core.exceptions import ValidationError
from django.core.validators import validate_email
from django.db import transaction
from django.db.models import Count, Q
from django.http import FileResponse, Http404, HttpResponse, StreamingHttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_http_methods, require_POST

from . import similarity
from .models import (
    Block,
    Department,
    Faculty,
    Announcement,
    Assignment,
    Attendance,
    Course,
    Invitation,
    LiveClass,
    Person,
    Post,
    Resource,
    SimilarityCheck,
    Submission,
    Topic,
    Video,
    audit,
)


class EmailSignIn(ModelBackend):
    """Let a person sign in with the email address on their account."""

    def authenticate(self, request, username=None, password=None, **kwargs):
        if not username or password is None:
            return None
        if "@" not in username:
            return self.by_student_id(username, password)
        found = list(
            Person.objects.filter(email__iexact=username.strip(), is_active=True)[:2]
        )
        if len(found) != 1:
            Person().set_password(password)  # Spend the same time either way.
            return None
        person = found[0]
        if person.check_password(password) and self.user_can_authenticate(person):
            return person
        return None


    def by_student_id(self, typed, password):
        """Sign in with a student registration number. The number is unique
        inside one institution, so the password decides between institutions."""
        from .models import clean_id

        number = clean_id(typed)
        found = (
            list(
                Person.objects.filter(
                    student_id=number, role="student", is_active=True
                )[:6]
            )
            if len(number) >= 3
            else []
        )
        matched = [
            p
            for p in found
            if p.check_password(password) and self.user_can_authenticate(p)
        ]
        if not found:
            Person().set_password(password)  # Spend the same time either way.
        return matched[0] if len(matched) == 1 else None


# ---------------------------------------------------------------- helpers


def member(view):
    """Signed-in lecturers and students only."""

    @wraps(view)
    @login_required
    def inner(request, *args, **kwargs):
        u = request.user
        if u.is_superuser:
            return redirect("/admin/")
        if not u.institution_id:
            raise Http404
        if u.desk:
            return redirect(u.desk)
        return view(request, *args, **kwargs)

    return inner


def course_of(request, pk):
    from .views import courses

    c = get_object_or_404(courses(request.user), pk=pk)
    return c, c.lecturer_id == request.user.id


def page(request, name, c, tab, teaches, **more):
    return render(
        request,
        "campus/%s.html" % name,
        dict(course=c, tab=tab, teaches=teaches, **more),
    )


def slow(request, action):
    from .views import SLOW, throttled

    if throttled(request.user, action):
        messages.error(request, SLOW)
        return True
    return False


def blocked_by(user):
    return set(Block.objects.filter(owner=user).values_list("person_id", flat=True))


def lecturer_only(teaches):
    if not teaches:
        raise Http404


KINDS = {
    "mp4": "video/mp4",
    "m4v": "video/mp4",
    "webm": "video/webm",
    "mp3": "audio/mpeg",
    "m4a": "audio/mp4",
    "ogg": "audio/ogg",
    "wav": "audio/wav",
    "vtt": "text/vtt",
    "pdf": "application/pdf",
    "epub": "application/epub+zip",
    "txt": "text/plain; charset=utf-8",
}
RECORDINGS = ("mp4", "m4v", "webm", "mp3", "m4a", "ogg", "wav")
WORK = (
    "pdf doc docx odt rtf txt md ppt pptx xls xlsx csv zip jpg jpeg png "
    "mp3 m4a wav brf"
).split()


def ending(upload):
    name = getattr(upload, "name", "") or ""
    return name.rsplit(".", 1)[-1].lower() if "." in name else ""


def stream(request, field, download=""):
    """Send a stored file, honouring byte ranges so that recordings can seek."""
    try:
        path = Path(field.path)
        size = path.stat().st_size
    except (ValueError, OSError):
        raise Http404
    kind = KINDS.get(path.suffix[1:].lower(), "application/octet-stream")
    wanted = re.fullmatch(
        r"bytes=(\d*)-(\d*)", request.headers.get("Range", "").strip()
    )
    if wanted and (wanted.group(1) or wanted.group(2)):
        first, last = wanted.groups()
        if first:
            start = int(first)
            end = min(int(last), size - 1) if last else size - 1
        else:
            start, end = max(size - int(last), 0), size - 1
        if start >= size or start > end:
            response = HttpResponse(status=416)
            response["Content-Range"] = "bytes */%d" % size
            return response

        def part(left=end - start + 1):
            with open(path, "rb") as f:
                f.seek(start)
                while left > 0:
                    block = f.read(min(262144, left))
                    if not block:
                        break
                    left -= len(block)
                    yield block

        response = StreamingHttpResponse(part(), status=206, content_type=kind)
        response["Content-Range"] = "bytes %d-%d/%d" % (start, end, size)
        response["Content-Length"] = str(end - start + 1)
    else:
        response = FileResponse(open(path, "rb"), content_type=kind)
    response["Accept-Ranges"] = "bytes"
    response["X-Content-Type-Options"] = "nosniff"
    if download:
        safe = re.sub(r"[^A-Za-z0-9._ -]", "", download)[:100] or "file"
        response["Content-Disposition"] = 'attachment; filename="%s"' % safe
    return response


# ------------------------------------------------------------------ forms


class Plain(forms.Form):
    """Shared look: every field gets a visible label and a full-width control."""

    required_css_class = "needed"

    def __init__(self, *args, **kwargs):
        kwargs.setdefault("label_suffix", "")
        super().__init__(*args, **kwargs)
        for name, field in self.fields.items():
            if field.label is None:
                field.label = name.replace("_", " ").capitalize()
            if not field.required and not isinstance(field, forms.BooleanField):
                field.label = "%s (optional)" % field.label


class When(Plain):
    """A date and a time as two simple fields, which screen readers handle well."""

    date = forms.DateField(
        label="Date", widget=forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d")
    )
    time = forms.TimeField(
        label="Time (West Africa Time)",
        widget=forms.TimeInput(attrs={"type": "time"}, format="%H:%M"),
    )

    def moment(self, data):
        if data.get("date") and data.get("time"):
            return timezone.make_aware(datetime.combine(data["date"], data["time"]))
        return None


class AnnouncementForm(Plain):
    title = forms.CharField(max_length=150)
    body = forms.CharField(
        label="Announcement", max_length=5000, widget=forms.Textarea(attrs={"rows": 6})
    )


class VideoForm(Plain):
    title = forms.CharField(max_length=150)
    about = forms.CharField(
        label="What the recording covers",
        max_length=2000,
        required=False,
        widget=forms.Textarea(attrs={"rows": 3}),
    )
    file = forms.FileField(
        label="Recording file",
        required=False,
        help_text="Video: MP4 or WebM. Audio: MP3, M4A, OGG or WAV.",
    )
    link = forms.URLField(
        label="Or a link to the recording",
        max_length=500,
        required=False,
        assume_scheme="https",
        help_text="For example a YouTube or Vimeo address. It opens in a new tab.",
    )
    captions = forms.FileField(
        label="Captions file",
        required=False,
        help_text="A WebVTT (.vtt) file, shown as captions on an uploaded video.",
    )
    transcript = forms.CharField(
        label="Transcript or full description",
        max_length=120000,
        widget=forms.Textarea(attrs={"rows": 10}),
        help_text=(
            "Required. Write what is said, and describe what is shown and not "
            "said. Students who cannot see or hear the recording rely on this."
        ),
    )

    def clean(self):
        data = super().clean()
        upload, link = data.get("file"), data.get("link")
        if bool(upload) == bool(link):
            raise ValidationError("Give either a recording file or a link, not both.")
        if link and not link.startswith("https://"):
            self.add_error("link", "Use a link that starts with https://")
        if upload:
            if ending(upload) not in RECORDINGS:
                self.add_error("file", "Use an MP4, WebM, MP3, M4A, OGG or WAV file.")
            elif upload.size > settings.VIDEO_MAX_MB * 1000000:
                self.add_error(
                    "file",
                    "The file is larger than %d MB. Give a link instead."
                    % settings.VIDEO_MAX_MB,
                )
        captions = data.get("captions")
        if captions and (ending(captions) != "vtt" or captions.size > 1000000):
            self.add_error("captions", "Use a WebVTT (.vtt) file smaller than 1 MB.")
        return data


class LiveForm(When):
    title = forms.CharField(max_length=150)
    minutes = forms.TypedChoiceField(
        label="Length",
        coerce=int,
        initial=60,
        choices=[(n, "%d minutes" % n) for n in (30, 45, 60, 90, 120, 180)],
    )
    link = forms.URLField(
        label="Use another meeting link",
        max_length=500,
        required=False,
        assume_scheme="https",
        help_text=(
            "Leave empty to use the built-in live room. Fill in only to hold "
            "the class on Zoom, Google Meet or Microsoft Teams."
        ),
    )
    notes = forms.CharField(
        label="Notes for students",
        max_length=2000,
        required=False,
        widget=forms.Textarea(attrs={"rows": 3}),
    )
    field_order = ["title", "date", "time", "minutes", "notes", "link"]

    def clean(self):
        data = super().clean()
        data["starts"] = self.moment(data)
        if data["starts"] and data["starts"] < timezone.now() - timedelta(hours=1):
            raise ValidationError("Choose a date and time that has not passed.")
        if data.get("link") and not data["link"].startswith("https://"):
            self.add_error("link", "Use a link that starts with https://")
        return data


class TopicForm(Plain):
    title = forms.CharField(label="Topic", max_length=150)
    body = forms.CharField(
        label="Your message", max_length=5000, widget=forms.Textarea(attrs={"rows": 5})
    )


class PostForm(Plain):
    body = forms.CharField(
        label="Your reply", max_length=5000, widget=forms.Textarea(attrs={"rows": 4})
    )


class AssignmentForm(When):
    title = forms.CharField(max_length=150)
    instructions = forms.CharField(
        max_length=10000, widget=forms.Textarea(attrs={"rows": 8})
    )
    points = forms.IntegerField(
        label="Marks available", min_value=1, max_value=1000, initial=100
    )
    student_check = forms.BooleanField(
        label=(
            "Let students check their answer for similarity before handing in "
            "(up to 3 checks each, 2,500 words a check)"
        ),
        required=False,
        initial=True,
    )
    field_order = ["title", "instructions", "date", "time", "points", "student_check"]

    def clean(self):
        data = super().clean()
        data["due"] = self.moment(data)
        return data


class SubmissionForm(Plain):
    text = forms.CharField(
        label="Your answer",
        max_length=30000,
        required=False,
        widget=forms.Textarea(attrs={"rows": 10}),
    )
    file = forms.FileField(
        label="Or attach a file",
        required=False,
        help_text=(
            "Documents, slides, spreadsheets, images, braille (.brf) or an "
            "audio answer (MP3, M4A, WAV)."
        ),
    )

    def __init__(self, *args, has_file=False, **kwargs):
        super().__init__(*args, **kwargs)
        self.has_file = has_file

    def clean(self):
        data = super().clean()
        upload = data.get("file")
        if not (data.get("text") or "").strip() and not upload and not self.has_file:
            raise ValidationError("Write an answer or attach a file.")
        if upload:
            if ending(upload) not in WORK:
                self.add_error("file", "This kind of file is not accepted.")
            elif upload.size > settings.WORK_MAX_MB * 1000000:
                self.add_error(
                    "file", "The file is larger than %d MB." % settings.WORK_MAX_MB
                )
        return data


class GradeForm(Plain):
    grade = forms.DecimalField(
        label="Mark", max_digits=6, decimal_places=1, min_value=0
    )
    feedback = forms.CharField(
        max_length=5000, required=False, widget=forms.Textarea(attrs={"rows": 3})
    )

    def __init__(self, *args, points=100, **kwargs):
        super().__init__(*args, **kwargs)
        self.points = points
        self.fields["grade"].label = "Mark out of %d" % points

    def clean_grade(self):
        grade = self.cleaned_data["grade"]
        if grade > self.points:
            raise ValidationError("The mark cannot be more than %d." % self.points)
        return grade


class ReasonForm(Plain):
    reason = forms.CharField(
        label="Reason for absence",
        max_length=1000,
        widget=forms.Textarea(attrs={"rows": 3}),
        help_text="Only your lecturer can read this. Other students cannot.",
    )


class InviteForm(Plain):
    name = forms.CharField(label="Lecturer's full name", max_length=120)
    email = forms.EmailField(label="Lecturer's email address", max_length=254)


class BulkForm(Plain):
    people = forms.CharField(
        label="List of lecturers",
        required=False,
        max_length=60000,
        widget=forms.Textarea(attrs={"rows": 8}),
        help_text="One lecturer on each line: full name, then a comma, then the email address.",
    )
    file = forms.FileField(
        label="Or upload the list",
        required=False,
        help_text="A CSV or text file with a name and an email address on each line.",
    )

    def clean(self):
        data = super().clean()
        text = data.get("people") or ""
        upload = data.get("file")
        if upload:
            if upload.size > 300000:
                raise ValidationError("The file is larger than 300 KB.")
            text += "\n" + upload.read().decode("utf-8-sig", errors="replace")
        if not text.strip():
            raise ValidationError("Type the list or upload a file.")
        data["rows"] = text.splitlines()
        return data


# --------------------------------------------------------------- courses


@member
def course_list(request):
    from .views import courses

    return render(
        request,
        "campus/courses.html",
        {
            "courses": courses(request.user)
            .annotate(size=Count("students"))
            .order_by("code"),
            "teacher": request.user.role == "lecturer",
            "tab": "courses",
        },
    )


@member
def course_home(request, pk):
    c, teaches = course_of(request, pk)
    u = request.user
    now = timezone.now()
    live = [
        x
        for x in LiveClass.objects.filter(
            course=c, cancelled=False, starts__gte=now - timedelta(hours=4)
        )[:6]
        if x.state != "ended"
    ][:3]
    work = Assignment.objects.filter(course=c)
    if not teaches:
        work = work.exclude(submission__student=u).filter(
            due__gte=now - timedelta(days=14)
        )
    return page(
        request,
        "home",
        c,
        "home",
        teaches,
        announcements=Announcement.objects.filter(course=c).select_related("author")[
            :5
        ],
        live=live,
        work=work[:5],
        students=c.students.count() if teaches else None,
    )


@member
@require_http_methods(["GET", "POST"])
def announce(request, pk):
    c, teaches = course_of(request, pk)
    lecturer_only(teaches)
    form = AnnouncementForm(request.POST or None)
    if request.method == "POST" and form.is_valid() and not slow(request, "post"):
        Announcement.objects.create(course=c, author=request.user, **form.cleaned_data)
        audit(request.user, "announcement_posted", c.code)
        messages.success(request, "Announcement posted.")
        return redirect("/c/%d/" % c.pk)
    return page(
        request,
        "form",
        c,
        "home",
        teaches,
        form=form,
        heading="New announcement",
        action="Post announcement",
        back="/c/%d/" % c.pk,
    )


@member
@require_POST
def announce_remove(request, pk, item):
    c, teaches = course_of(request, pk)
    lecturer_only(teaches)
    get_object_or_404(Announcement, pk=item, course=c).delete()
    messages.success(request, "Announcement removed.")
    return redirect("/c/%d/" % c.pk)


@member
def readings(request, pk):
    from .views import materials

    c, teaches = course_of(request, pk)
    return page(
        request,
        "readings",
        c,
        "readings",
        teaches,
        books=materials(request.user).filter(course=c).defer("sections"),
    )


# ---------------------------------------------------------------- videos


def videos_of(c, teaches):
    found = Video.objects.filter(course=c)
    return found if teaches else found.filter(withdrawn=False)


@member
def videos(request, pk):
    c, teaches = course_of(request, pk)
    return page(request, "videos", c, "videos", teaches, videos=videos_of(c, teaches))


@member
@require_http_methods(["GET", "POST"])
def video_new(request, pk):
    c, teaches = course_of(request, pk)
    lecturer_only(teaches)
    form = VideoForm(request.POST or None, request.FILES or None)
    if request.method == "POST" and form.is_valid() and not slow(request, "upload"):
        d = form.cleaned_data
        v = Video.objects.create(
            course=c,
            title=d["title"],
            about=d["about"],
            link=d["link"] or "",
            transcript=d["transcript"],
            file=d["file"] or "",
            captions=d["captions"] or "",
        )
        audit(request.user, "recording_added", d["title"])
        messages.success(request, "Recording added.")
        return redirect("/c/%d/videos/%d/" % (c.pk, v.pk))
    return page(
        request,
        "form",
        c,
        "videos",
        teaches,
        form=form,
        heading="Add a recording",
        action="Add recording",
        back="/c/%d/videos/" % c.pk,
        files=True,
        note=(
            "Add a video or audio recording for this course. Uploads may be up "
            "to %d MB. For longer recordings, give a link." % settings.VIDEO_MAX_MB
        ),
    )


@member
@require_http_methods(["GET", "POST"])
def video(request, pk, item):
    c, teaches = course_of(request, pk)
    v = get_object_or_404(videos_of(c, teaches), pk=item)
    if request.method == "POST":
        lecturer_only(teaches)
        v.withdrawn = not v.withdrawn
        v.save(update_fields=["withdrawn"])
        messages.success(
            request,
            "Recording hidden from students." if v.withdrawn else "Recording restored.",
        )
        return redirect("/c/%d/videos/%d/" % (c.pk, v.pk))
    return page(
        request,
        "video",
        c,
        "videos",
        teaches,
        video=v,
        sound=bool(v.file)
        and Path(v.file.name).suffix[1:] in ("mp3", "m4a", "ogg", "wav"),
    )


@member
def video_file(request, pk, item, what):
    c, teaches = course_of(request, pk)
    v = get_object_or_404(videos_of(c, teaches), pk=item)
    field = v.captions if what == "captions" else v.file
    if not field:
        raise Http404
    return stream(request, field)


# ------------------------------------------------------------ live classes


def room_address(live, person, teaches):
    if live.link:
        return live.link
    options = [
        "userInfo.displayName=" + quote(json.dumps(person.label)),
        "config.subject=" + quote(json.dumps(live.title)),
    ]
    if not teaches:
        options += [
            "config.startWithAudioMuted=true",
            "config.startWithVideoMuted=true",
        ]
    return "https://%s/%s#%s" % (settings.LIVE_SERVER, live.room, "&".join(options))


@member
def live_list(request, pk):
    c, teaches = course_of(request, pk)
    classes = list(LiveClass.objects.filter(course=c))
    return page(
        request,
        "live_list",
        c,
        "live",
        teaches,
        coming=[x for x in classes if x.state in ("upcoming", "open")],
        past=[x for x in reversed(classes) if x.state in ("ended", "cancelled")][:30],
    )


@member
@require_http_methods(["GET", "POST"])
def live_new(request, pk):
    c, teaches = course_of(request, pk)
    lecturer_only(teaches)
    form = LiveForm(request.POST or None)
    if request.method == "POST" and form.is_valid() and not slow(request, "post"):
        d = form.cleaned_data
        live = LiveClass.objects.create(
            course=c,
            title=d["title"],
            starts=d["starts"],
            minutes=d["minutes"],
            link=d["link"] or "",
            notes=d["notes"],
        )
        audit(request.user, "live_class_scheduled", c.code)
        messages.success(request, "Live class scheduled.")
        return redirect("/c/%d/live/%d/" % (c.pk, live.pk))
    return page(
        request,
        "form",
        c,
        "live",
        teaches,
        form=form,
        heading="Schedule a live class",
        action="Schedule class",
        back="/c/%d/live/" % c.pk,
        note=(
            "Students see the class in this course and join with one button. "
            "The app creates a private live room for you."
        ),
    )


@member
@require_http_methods(["GET", "POST"])
def live(request, pk, item):
    c, teaches = course_of(request, pk)
    u = request.user
    lv = get_object_or_404(LiveClass, pk=item, course=c)
    here = "/c/%d/live/%d/" % (c.pk, lv.pk)
    mine = None if teaches else Attendance.objects.filter(live=lv, student=u).first()
    form = ReasonForm(initial={"reason": mine.reason if mine else ""})
    if request.method == "POST":
        do = request.POST.get("do")
        if (
            do == "join"
            and lv.state == "open"
            or (do == "join" and teaches and lv.state != "cancelled")
        ):
            if not teaches:
                Attendance.objects.update_or_create(
                    live=lv,
                    student=u,
                    defaults={"present": True, "joined": timezone.now()},
                )
            return redirect(here + "room/")
        if do == "reason" and not teaches:
            form = ReasonForm(request.POST)
            if form.is_valid() and not slow(request, "post"):
                Attendance.objects.update_or_create(
                    live=lv,
                    student=u,
                    defaults={
                        "reason": form.cleaned_data["reason"],
                        "reason_at": timezone.now(),
                    },
                )
                messages.success(request, "Your reason was sent to your lecturer.")
                return redirect(here)
        elif teaches and do == "cancel":
            lv.cancelled = True
            lv.save(update_fields=["cancelled"])
            messages.success(request, "Live class cancelled.")
            return redirect(here)
        elif teaches and do in ("present", "absent"):
            student = get_object_or_404(c.students, pk=request.POST.get("student"))
            Attendance.objects.update_or_create(
                live=lv, student=student, defaults={"present": do == "present"}
            )
            messages.success(
                request,
                "%s marked %s."
                % (student.label, "present" if do == "present" else "absent"),
            )
            return redirect(here)
        elif do != "reason":
            messages.error(request, "This class cannot be joined now.")
            return redirect(here)
    register = None
    if teaches:
        records = {a.student_id: a for a in Attendance.objects.filter(live=lv)}
        register = [
            (s, records.get(s.pk))
            for s in c.students.order_by("last_name", "first_name")
        ]
        if request.GET.get("format") == "csv":
            out = io.StringIO()
            sheet = csv.writer(out)
            sheet.writerow(
                [
                    "Student",
                    "Registration number",
                    "Username",
                    "Attendance",
                    "Joined",
                    "Reason for absence",
                ]
            )
            for s, a in register:
                sheet.writerow(
                    [
                        s.label,
                        s.student_id,
                        s.username,
                        "Present" if a and a.present else "Absent",
                        (
                            timezone.localtime(a.joined).strftime("%Y-%m-%d %H:%M")
                            if a and a.joined
                            else ""
                        ),
                        a.reason if a else "",
                    ]
                )
            response = HttpResponse(
                out.getvalue(), content_type="text/csv; charset=utf-8"
            )
            response["Content-Disposition"] = 'attachment; filename="attendance.csv"'
            audit(u, "attendance_downloaded", c.code)
            return response
    return page(
        request,
        "live",
        c,
        "live",
        teaches,
        live=lv,
        mine=mine,
        form=form,
        register=register,
        present=sum(1 for _, a in register if a and a.present) if register else 0,
    )


@member
def live_room(request, pk, item):
    c, teaches = course_of(request, pk)
    lv = get_object_or_404(LiveClass, pk=item, course=c, cancelled=False)
    if not teaches and (
        lv.state != "open"
        or not Attendance.objects.filter(
            live=lv, student=request.user, present=True
        ).exists()
    ):
        return redirect("/c/%d/live/%d/" % (c.pk, lv.pk))
    return page(
        request,
        "room",
        c,
        "live",
        teaches,
        live=lv,
        address=room_address(lv, request.user, teaches),
        live_server=settings.LIVE_SERVER,
        embed=settings.LIVE_EMBED and not lv.link,
    )


# ------------------------------------------------------------ discussions


@member
@require_http_methods(["GET", "POST"])
def topics(request, pk):
    c, teaches = course_of(request, pk)
    form = TopicForm(request.POST or None)
    if request.method == "POST" and form.is_valid() and not slow(request, "post"):
        t = Topic.objects.create(course=c, author=request.user, **form.cleaned_data)
        return redirect("/c/%d/discussions/%d/" % (c.pk, t.pk))
    return page(
        request,
        "topics",
        c,
        "discussions",
        teaches,
        form=form,
        blocked=blocked_by(request.user),
        topics=Topic.objects.filter(course=c)
        .select_related("author")
        .annotate(replies=Count("posts", filter=Q(posts__removed=False))),
    )


@member
@require_http_methods(["GET", "POST"])
def topic(request, pk, item):
    c, teaches = course_of(request, pk)
    t = get_object_or_404(Topic, pk=item, course=c)
    here = "/c/%d/discussions/%d/" % (c.pk, t.pk)
    form = PostForm()
    if request.method == "POST":
        do = request.POST.get("do", "reply")
        if do == "reply":
            form = PostForm(request.POST)
            if t.closed:
                messages.error(request, "This topic is closed.")
                return redirect(here)
            if form.is_valid() and not slow(request, "post"):
                p = Post.objects.create(
                    topic=t, author=request.user, **form.cleaned_data
                )
                Topic.objects.filter(pk=t.pk).update(active=timezone.now())
                messages.success(request, "Reply posted.")
                return redirect(here + "#post%d" % p.pk)
        else:
            lecturer_only(teaches)
            if do in ("pin", "close"):
                field = "pinned" if do == "pin" else "closed"
                setattr(t, field, not getattr(t, field))
                t.save(update_fields=[field])
            elif do == "remove":
                Post.objects.filter(topic=t, pk=request.POST.get("post")).update(
                    removed=True
                )
                audit(request.user, "post_removed", c.code)
            elif do == "delete":
                t.delete()
                audit(request.user, "topic_removed", c.code)
                messages.success(request, "Topic removed.")
                return redirect("/c/%d/discussions/" % c.pk)
            messages.success(request, "Done.")
            return redirect(here)
    return page(
        request,
        "topic",
        c,
        "discussions",
        teaches,
        topic=t,
        blocked=blocked_by(request.user),
        posts=t.posts.select_related("author"),
        form=form,
    )


# ------------------------------------------------------ assignments, grades


@member
def assignments(request, pk):
    c, teaches = course_of(request, pk)
    u = request.user
    work = Assignment.objects.filter(course=c)
    if teaches:
        rows = [
            (a, None, a.handed, a.handed - a.marked)
            for a in work.annotate(
                handed=Count("submission"),
                marked=Count("submission", filter=Q(submission__grade__isnull=False)),
            )
        ]
    else:
        mine = {
            s.assignment_id: s
            for s in Submission.objects.filter(assignment__course=c, student=u)
        }
        rows = [(a, mine.get(a.pk), 0, 0) for a in work]
    return page(request, "assignments", c, "assignments", teaches, rows=rows)


@member
@require_http_methods(["GET", "POST"])
def assignment_new(request, pk):
    c, teaches = course_of(request, pk)
    lecturer_only(teaches)
    form = AssignmentForm(request.POST or None)
    if request.method == "POST" and form.is_valid() and not slow(request, "post"):
        d = form.cleaned_data
        a = Assignment.objects.create(
            course=c,
            title=d["title"],
            instructions=d["instructions"],
            due=d["due"],
            points=d["points"],
            student_check=d["student_check"],
        )
        audit(request.user, "assignment_set", c.code)
        messages.success(request, "Assignment set.")
        return redirect("/c/%d/assignments/%d/" % (c.pk, a.pk))
    return page(
        request,
        "form",
        c,
        "assignments",
        teaches,
        form=form,
        heading="Set an assignment",
        action="Set assignment",
        back="/c/%d/assignments/" % c.pk,
    )


@member
@require_http_methods(["GET", "POST"])
def assignment(request, pk, item):
    c, teaches = course_of(request, pk)
    u = request.user
    a = get_object_or_404(Assignment, pk=item, course=c)
    here = "/c/%d/assignments/%d/" % (c.pk, a.pk)
    if teaches:
        open_form = None
        if request.method == "POST" and request.POST.get("do") == "student_check":
            a.student_check = not a.student_check
            a.save(update_fields=["student_check"])
            audit(u, "similarity_on" if a.student_check else "similarity_off", c.code)
            messages.success(
                request,
                "Students can now check their answers for similarity."
                if a.student_check
                else "The similarity check is now switched off for students.",
            )
            return redirect(here)
        if request.method == "POST":
            s = get_object_or_404(
                Submission, pk=request.POST.get("submission"), assignment=a
            )
            open_form = GradeForm(request.POST, points=a.points, prefix="s%d" % s.pk)
            if open_form.is_valid():
                s.grade = open_form.cleaned_data["grade"]
                s.feedback = open_form.cleaned_data["feedback"]
                s.graded_at = timezone.now()
                s.save(update_fields=["grade", "feedback", "graded_at"])
                audit(u, "work_marked", c.code)
                messages.success(request, "Mark saved for %s." % s.student.label)
                return redirect(here + "#work%d" % s.pk)
        handed = {
            s.student_id: s
            for s in Submission.objects.filter(assignment=a).select_related("student")
        }
        rows = []
        for student in c.students.order_by("last_name", "first_name"):
            s = handed.get(student.pk)
            form = None
            if s:
                form = (
                    open_form
                    if open_form is not None and open_form.prefix == "s%d" % s.pk
                    else GradeForm(
                        points=a.points,
                        prefix="s%d" % s.pk,
                        initial={"grade": s.grade, "feedback": s.feedback},
                    )
                )
            rows.append((student, s, form))
        return render(
            request,
            "campus/marking.html",
            dict(
                course=c,
                tab="assignments",
                teaches=True,
                work=a,
                rows=rows,
                handed=len(handed),
            ),
            status=200 if open_form is None else 400,
        )
    s = Submission.objects.filter(assignment=a, student=u).first()
    locked = bool(s and s.grade is not None)
    form = SubmissionForm(
        request.POST or None,
        request.FILES or None,
        has_file=bool(s and s.file),
        initial={"text": s.text if s else ""},
    )
    used = SimilarityCheck.objects.filter(assignment=a, student=u).count()
    left = max(similarity.STUDENT_CHECKS - used, 0)
    report = problem = None
    if request.method == "POST" and request.POST.get("do") == "check" and not locked:
        text = (request.POST.get("text") or "")[:30000]
        size = similarity.count(text)
        if not a.student_check:
            problem = "Your lecturer has switched off the similarity check for this assignment."
        elif not left:
            problem = "You have used all %d similarity checks for this assignment." % similarity.STUDENT_CHECKS
        elif size < similarity.SHORTEST:
            problem = "Type at least %d words in Your answer, then check again. This did not use a check." % similarity.SHORTEST
        elif size > similarity.STUDENT_WORDS:
            problem = (
                "The check takes up to 2,500 words and your answer has %d. Check a "
                "shorter part of it. This did not use a check." % size
            )
        elif not slow(request, "submit"):
            report = similarity_library(a, c).compare(text, skip={("work", u.pk)})
            # Students see where their own wording matches, never whose work it matches.
            for source in report["sources"]:
                if source["key"][0] == "work":
                    source["label"] = "Another student’s answer to this assignment"
            report["level"] = similarity.level(report["percent"])
            SimilarityCheck.objects.create(
                assignment=a, student=u, words=size, percent=report["percent"]
            )
            left -= 1
            audit(u, "similarity_checked", c.code)
        form = SubmissionForm(
            initial={"text": text}, has_file=bool(s and s.file)
        )
    elif request.method == "POST":
        if locked:
            messages.error(
                request, "This work has been marked and can no longer be changed."
            )
            return redirect(here)
        if form.is_valid() and not slow(request, "submit"):
            d = form.cleaned_data
            with transaction.atomic():
                s, _ = Submission.objects.get_or_create(assignment=a, student=u)
                s.text = d["text"]
                s.submitted = timezone.now()
                if d["file"]:
                    if s.file:
                        s.file.delete(save=False)
                    s.file = d["file"]
                    s.filename = re.sub(r"[^\w. -]", "", d["file"].name)[-120:]
                    s.extracted = text_of(d["file"])
                s.save()
            audit(u, "work_submitted", c.code)
            messages.success(request, "Your work was submitted.")
            return redirect(here)
    return page(
        request,
        "assignment",
        c,
        "assignments",
        teaches,
        work=a,
        mine=s,
        form=form,
        locked=locked,
        report=report,
        problem=problem,
        checks_left=left,
        checks_all=similarity.STUDENT_CHECKS,
    )


def text_of(upload):
    """Text of an attached TXT, DOCX or PDF, for the similarity check."""
    import subprocess
    import sys

    kind = ending(upload)
    if kind not in ("txt", "docx", "pdf") or upload.size > 5000000:
        return ""
    try:
        upload.seek(0)
        child = subprocess.run(
            [sys.executable, str(Path(__file__).with_name("extract.py")), kind],
            input=upload.read(),
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            timeout=12,
            env={"LANG": "C.UTF-8"},
            check=True,
        )
        return (json.loads(child.stdout).get("text") or "")[:120000]
    except (subprocess.SubprocessError, ValueError, OSError):
        return ""
    finally:
        upload.seek(0)


def similarity_library(a, c):
    """Everything an answer to this assignment is compared with."""
    from .models import Material

    lib = similarity.Library(ignore=a.instructions)
    for s in Submission.objects.filter(assignment=a).select_related("student"):
        lib.add(("work", s.student_id), s.student.label, s.text + "\n" + s.extracted)
    for b in Material.objects.filter(course=c, withdrawn=False):
        lib.add(
            ("reading", b.pk),
            "Course reading: " + b.title,
            "\n".join(x.get("heading", "") + "\n" + x.get("text", "") for x in b.sections),
        )
    return lib


@member
def similarity_report(request, pk, item):
    """For the lecturer: every handed-in answer compared with the others."""
    c, teaches = course_of(request, pk)
    lecturer_only(teaches)
    a = get_object_or_404(Assignment, pk=item, course=c)
    lib = similarity_library(a, c)
    used = {}
    for x in SimilarityCheck.objects.filter(assignment=a):
        used[x.student_id] = used.get(x.student_id, 0) + 1
    rows = []
    for s in (
        Submission.objects.filter(assignment=a)
        .select_related("student")
        .order_by("student__last_name", "student__first_name")
    ):
        r = lib.compare(s.text + "\n" + s.extracted, skip={("work", s.student_id)})
        r["level"] = similarity.level(r["percent"])
        r["unread"] = bool(s.file) and not s.extracted
        rows.append((s, r, used.get(s.student_id, 0)))
    audit(request.user, "similarity_report", c.code)
    return page(
        request,
        "similarity",
        c,
        "assignments",
        teaches,
        work=a,
        rows=rows,
        checks_all=similarity.STUDENT_CHECKS,
    )


@member
def work_file(request, pk, item):
    c, teaches = course_of(request, pk)
    s = get_object_or_404(Submission, pk=item, assignment__course=c)
    if not teaches and s.student_id != request.user.id:
        raise Http404
    if not s.file:
        raise Http404
    return stream(request, s.file, download=s.filename or "submission")


@member
def grades(request, pk):
    c, teaches = course_of(request, pk)
    u = request.user
    work = list(Assignment.objects.filter(course=c))
    if not teaches:
        mine = {
            s.assignment_id: s
            for s in Submission.objects.filter(assignment__course=c, student=u)
        }
        rows = [(a, mine.get(a.pk)) for a in work]
        marked = [(s.grade, a.points) for a, s in rows if s and s.grade is not None]
        return page(
            request,
            "grades",
            c,
            "grades",
            teaches,
            rows=rows,
            earned=sum((g for g, _ in marked), Decimal(0)),
            possible=sum(p for _, p in marked),
        )
    marks = {}
    for s in Submission.objects.filter(assignment__course=c):
        marks[(s.student_id, s.assignment_id)] = s
    table = []
    for student in c.students.order_by("last_name", "first_name"):
        cells = [marks.get((student.pk, a.pk)) for a in work]
        got = [x.grade for x in cells if x and x.grade is not None]
        table.append((student, cells, sum(got, Decimal(0)) if got else None))
    if request.GET.get("format") == "csv":
        out = io.StringIO()
        sheet = csv.writer(out)
        sheet.writerow(
            ["Student", "Registration number", "Username"]
            + ["%s (out of %d)" % (a.title, a.points) for a in work]
            + ["Total"]
        )
        for student, cells, total in table:
            sheet.writerow(
                [student.label, student.student_id, student.username]
                + ["" if not x or x.grade is None else x.grade for x in cells]
                + ["" if total is None else total]
            )
        response = HttpResponse(out.getvalue(), content_type="text/csv; charset=utf-8")
        response["Content-Disposition"] = 'attachment; filename="grades.csv"'
        audit(u, "grades_downloaded", c.code)
        return response
    return page(request, "gradebook", c, "grades", teaches, work=work, table=table)


# ---------------------------------------------------- Head of Department


def hod_only(view):
    @wraps(view)
    @login_required
    def inner(request, *args, **kwargs):
        u = request.user
        if u.is_superuser:
            return redirect("/admin/")
        if u.role != "hod" or not u.department_id or not u.institution_id:
            raise Http404
        return view(request, *args, **kwargs)

    return inner


def desk_only(role):
    """A page for one managing role: institution administrator or dean."""

    def wrap(view):
        @wraps(view)
        @login_required
        def inner(request, *args, **kwargs):
            u = request.user
            if u.is_superuser:
                return redirect("/admin/")
            if u.role != role or not u.institution_id:
                raise Http404
            if role == "dean" and not u.faculty_id:
                raise Http404
            return view(request, *args, **kwargs)

        return inner

    return wrap


def issue(request, role, name, email, **fields):
    """Create an invitation from the signed-in person and return it with its
    private link and whether it was emailed."""
    from .views import invite_link, send_invitation

    invite, token = Invitation.issue(
        role=role,
        institution=request.user.institution,
        name=name[:120],
        email=email,
        created_by=request.user,
        **fields,
    )
    link = invite_link(request, token)
    return invite, link, send_invitation(invite, link)


def email_taken(email):
    if Person.objects.filter(email__iexact=email).exists():
        return "already has an account"
    if Invitation.objects.filter(
        email__iexact=email, used_at=None, revoked=False, expires__gt=timezone.now()
    ).exists():
        return "already has a waiting invitation"
    return ""


def open_invitations(**where):
    return Invitation.objects.filter(
        used_at=None, revoked=False, expires__gt=timezone.now(), **where
    )


class NameForm(Plain):
    name = forms.CharField(max_length=150)


class LeaderForm(Plain):
    """Invite the person who leads a faculty or a department."""

    unit = forms.ChoiceField()
    name = forms.CharField(label="Full name", max_length=120)
    email = forms.EmailField(label="Email address", max_length=254)

    def __init__(self, *args, units=(), label="", **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["unit"].label = label
        self.fields["unit"].choices = [("", "Choose")] + [
            (str(x.pk), x.name) for x in units
        ]


@desk_only("institution")
@require_http_methods(["GET", "POST"])
def institution_desk(request):
    """The institution administrator adds faculties and invites their Deans."""
    u = request.user
    school = u.institution
    faculties = Faculty.objects.filter(institution=school)
    add, lead, made = (
        NameForm(prefix="add"),
        LeaderForm(prefix="lead", units=faculties, label="Faculty"),
        [],
    )
    add.fields["name"].label = "Name of the faculty, school or college"
    if request.method == "POST":
        do = request.POST.get("do")
        if do == "cancel":
            open_invitations(institution=school, role="dean").filter(
                pk=request.POST.get("invitation") or 0
            ).update(revoked=True)
            messages.success(request, "Invitation cancelled.")
            return redirect("/institution/")
        if do == "add":
            add = NameForm(request.POST, prefix="add")
            add.fields["name"].label = "Name of the faculty, school or college"
            if add.is_valid():
                name = " ".join(add.cleaned_data["name"].split())
                if faculties.filter(name__iexact=name).exists():
                    add.add_error("name", "This faculty is already listed.")
                else:
                    Faculty.objects.create(institution=school, name=name)
                    audit(u, "faculty_added", name)
                    messages.success(
                        request, "%s was added. Now invite its Dean below." % name
                    )
                    return redirect("/institution/")
        elif do == "lead":
            lead = LeaderForm(
                request.POST, prefix="lead", units=faculties, label="Faculty"
            )
            if lead.is_valid() and not slow(request, "invite"):
                d = lead.cleaned_data
                why = email_taken(d["email"])
                if why:
                    lead.add_error("email", "This person %s." % why)
                else:
                    faculty = faculties.get(pk=d["unit"])
                    made.append(issue(request, "dean", d["name"], d["email"], faculty=faculty))
                    audit(u, "dean_invited", faculty.name)
                    lead = LeaderForm(prefix="lead", units=faculties, label="Faculty")
    rows = []
    for f in faculties:
        rows.append(
            {
                "faculty": f,
                "deans": Person.objects.filter(faculty=f, role="dean"),
                "departments": Department.objects.filter(faculty=f).count(),
            }
        )
    people = Person.objects.filter(institution=school)
    return render(
        request,
        "campus/institution.html",
        {
            "tab": "desk",
            "school": school,
            "add": add,
            "lead": lead,
            "made": made,
            "rows": rows,
            "waiting": open_invitations(institution=school, role="dean").select_related("faculty"),
            "unassigned": Department.objects.filter(institution=school, faculty=None),
            "counts": {
                "faculties": faculties.count(),
                "departments": Department.objects.filter(institution=school).count(),
                "lecturers": people.filter(role="lecturer").count(),
                "students": people.filter(role="student").count(),
                "courses": Course.objects.filter(institution=school).count(),
            },
            "mail": bool(settings.EMAIL_HOST),
        },
        status=400 if (request.method == "POST" and not made) else 200,
    )


@desk_only("dean")
@require_http_methods(["GET", "POST"])
def faculty_desk(request):
    """The Dean adds the faculty's departments and invites their Heads."""
    u = request.user
    faculty = u.faculty
    departments = Department.objects.filter(faculty=faculty).order_by("name")
    add, lead, made = (
        NameForm(prefix="add"),
        LeaderForm(prefix="lead", units=departments, label="Department"),
        [],
    )
    add.fields["name"].label = "Name of the department"
    if request.method == "POST":
        do = request.POST.get("do")
        if do == "cancel":
            open_invitations(role="hod", department__faculty=faculty).filter(
                pk=request.POST.get("invitation") or 0
            ).update(revoked=True)
            messages.success(request, "Invitation cancelled.")
            return redirect("/faculty/")
        if do == "add":
            add = NameForm(request.POST, prefix="add")
            add.fields["name"].label = "Name of the department"
            if add.is_valid():
                name = " ".join(add.cleaned_data["name"].split())
                found = Department.objects.filter(
                    institution=u.institution, name__iexact=name
                ).first()
                if found and found.faculty_id:
                    add.add_error("name", "This department is already listed.")
                else:
                    if found:  # A department added earlier without a faculty.
                        found.faculty = faculty
                        found.save(update_fields=["faculty"])
                    else:
                        Department.objects.create(
                            institution=u.institution, faculty=faculty, name=name
                        )
                    audit(u, "department_added", name)
                    messages.success(
                        request, "%s was added. Now invite its Head below." % name
                    )
                    return redirect("/faculty/")
        elif do == "lead":
            lead = LeaderForm(
                request.POST, prefix="lead", units=departments, label="Department"
            )
            if lead.is_valid() and not slow(request, "invite"):
                d = lead.cleaned_data
                why = email_taken(d["email"])
                if why:
                    lead.add_error("email", "This person %s." % why)
                else:
                    dept = departments.get(pk=d["unit"])
                    made.append(issue(request, "hod", d["name"], d["email"], department=dept))
                    audit(u, "hod_invited", dept.name)
                    lead = LeaderForm(prefix="lead", units=departments, label="Department")
    rows = []
    for d in departments:
        rows.append(
            {
                "department": d,
                "heads": Person.objects.filter(department=d, role="hod"),
                "lecturers": Person.objects.filter(department=d, role="lecturer").count(),
                "students": Person.objects.filter(department=d, role="student").count(),
            }
        )
    return render(
        request,
        "campus/faculty.html",
        {
            "tab": "desk",
            "faculty": faculty,
            "add": add,
            "lead": lead,
            "made": made,
            "rows": rows,
            "waiting": open_invitations(role="hod", department__faculty=faculty).select_related("department"),
            "mail": bool(settings.EMAIL_HOST),
        },
        status=400 if (request.method == "POST" and not made) else 200,
    )


class StudentRowForm(Plain):
    name = forms.CharField(label="Student's full name", max_length=120)
    email = forms.EmailField(label="Student's email address", max_length=254)
    student_id = forms.CharField(label="Student registration number", max_length=40)
    level = forms.CharField(
        label="Level or year of study",
        max_length=20,
        required=False,
        help_text="For example 100, 200 or ND 1. Lecturers can pick students by level.",
    )


class StudentListForm(BulkForm):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["people"].label = "List of students"
        self.fields["people"].help_text = (
            "One student on each line: full name, email address, registration "
            "number, level. Separate them with commas. The level may be left out."
        )
        self.fields["file"].help_text = (
            "A CSV or text file with the same four columns, saved from Excel as CSV."
        )


def student_problem(school, dept, email, number):
    """Why a student cannot be put on a department's list, or an empty string."""
    from .models import clean_id

    if len(number) < 3:
        return "no registration number"
    if Person.objects.filter(institution=school, student_id=number).exists():
        return "registration number %s already has an account" % number
    if Person.objects.filter(email__iexact=email).exists():
        return "this email address already has an account"
    waiting = open_invitations(institution=school)
    if waiting.filter(student_id=number).exclude(department=dept).exists():
        return "registration number %s is already invited elsewhere" % number
    if waiting.filter(student_id=number).exclude(email__iexact=email).exists():
        return (
            "registration number %s is already on the list with another email "
            "address; take that entry off the list first" % number
        )
    if waiting.filter(email__iexact=email).exclude(student_id=number).exists():
        return "this email address already has a waiting invitation"
    return ""


def list_student(request, dept, name, email, number, level):
    """Put one student on the department's list: a private invitation that the
    student completes with the same registration number."""
    from .models import clean_id

    kept = []
    # A fresh entry for the same student replaces the earlier link and keeps
    # the courses lecturers had already chosen for that student.
    for old in open_invitations(department=dept, role="student", student_id=number):
        kept += list(old.courses.all())
        old.revoked = True
        old.save(update_fields=["revoked"])
    made = issue(
        request, "student", name, email,
        department=dept, student_id=number, level=level[:20],
    )
    if kept:
        made[0].courses.set(kept)
    return made


def invite_lecturer(request, name, email):
    from .views import invite_link, send_invitation

    u = request.user
    invite, token = Invitation.issue(
        role="lecturer",
        institution=u.institution,
        department=u.department,
        name=name[:120],
        email=email,
        created_by=u,
    )
    link = invite_link(request, token)
    return invite, link, send_invitation(invite, link)


@hod_only
@require_http_methods(["GET", "POST"])
def department(request):
    from .models import clean_id

    u = request.user
    dept = u.department
    one, many, made, skipped = InviteForm(prefix="one"), BulkForm(prefix="many"), [], []
    student_one, student_many = StudentRowForm(prefix="s1"), StudentListForm(prefix="sm")
    listed, skipped_students = [], []
    waiting = Invitation.objects.filter(
        department=dept,
        role="lecturer",
        used_at=None,
        revoked=False,
        expires__gt=timezone.now(),
    )

    def taken(email):
        if Person.objects.filter(email__iexact=email).exists():
            return "already has an account"
        if waiting.filter(email__iexact=email).exists():
            return "already has a waiting invitation"
        return ""

    if request.method == "POST":
        do = request.POST.get("do")
        if do == "cancel":
            waiting.filter(pk=request.POST.get("invitation")).update(revoked=True)
            messages.success(request, "Invitation cancelled.")
            return redirect("/department/")
        if do == "unlist":
            open_invitations(department=dept, role="student").filter(
                pk=request.POST.get("invitation") or 0
            ).update(revoked=True)
            messages.success(request, "The student was taken off the list.")
            return redirect("/department/#h-students")
        if do == "student":
            student_one = StudentRowForm(request.POST, prefix="s1")
            if student_one.is_valid() and not slow(request, "invite"):
                d = student_one.cleaned_data
                number = clean_id(d["student_id"])
                why = student_problem(u.institution, dept, d["email"], number)
                if why:
                    student_one.add_error(None, "Not added: %s." % why)
                else:
                    listed.append(
                        list_student(request, dept, d["name"], d["email"], number, d["level"])
                    )
                    student_one = StudentRowForm(prefix="s1")
        elif do == "students":
            student_many = StudentListForm(request.POST, request.FILES, prefix="sm")
            if student_many.is_valid() and not slow(request, "bulk"):
                seen = set()
                for number_, line in enumerate(student_many.cleaned_data["rows"], 1):
                    line = line.strip()
                    parts = [p.strip(" \"'") for p in re.split(r"[,;\t]", line)]
                    parts = [p for p in parts if p]
                    if not parts or parts[0].lower().replace(" ", "") in (
                        "name", "fullname", "student", "studentname", "s/n", "sn",
                    ):
                        continue
                    emails = [p for p in parts if "@" in p]
                    rest = [p for p in parts if "@" not in p]
                    email = emails[0] if emails else ""
                    try:
                        validate_email(email)
                    except ValidationError:
                        skipped_students.append((number_, line[:80], "no valid email address"))
                        continue
                    if len(rest) < 2:
                        skipped_students.append(
                            (number_, line[:80], "needs a name and a registration number")
                        )
                        continue
                    name, reg = rest[0], clean_id(rest[1])
                    level = rest[2] if len(rest) > 2 else ""
                    why = student_problem(u.institution, dept, email, reg)
                    if reg in seen or email.lower() in seen:
                        skipped_students.append((number_, line[:80], "listed twice"))
                    elif why:
                        skipped_students.append((number_, line[:80], why))
                    elif len(listed) >= 300:
                        skipped_students.append(
                            (number_, line[:80], "over the limit of 300 in one upload")
                        )
                    else:
                        seen.update((reg, email.lower()))
                        listed.append(list_student(request, dept, name, email, reg, level))
                student_many = StudentListForm(prefix="sm")
        if listed:
            audit(u, "students_listed", "%s: %d" % (dept.name, len(listed)))
        if do == "one":
            one = InviteForm(request.POST, prefix="one")
            if one.is_valid() and not slow(request, "invite"):
                why = taken(one.cleaned_data["email"])
                if why:
                    one.add_error("email", "This person %s." % why)
                else:
                    invite, link, sent = invite_lecturer(request, **one.cleaned_data)
                    made.append((invite, link, sent))
                    one = InviteForm(prefix="one")
        elif do == "many":
            many = BulkForm(request.POST, request.FILES, prefix="many")
            if many.is_valid() and not slow(request, "bulk"):
                seen = set()
                for number, line in enumerate(many.cleaned_data["rows"], 1):
                    line = line.strip()
                    if not line or line.lower().replace(" ", "").startswith(
                        ("name,", "fullname,")
                    ):
                        continue
                    found = re.search(r"[^\s,;<>\"']+@[^\s,;<>\"']+", line)
                    email = found.group(0).strip(".") if found else ""
                    name = re.sub(r"[\s,;<>\"']+", " ", line.replace(email, "")).strip()
                    try:
                        validate_email(email)
                    except ValidationError:
                        skipped.append((number, line[:80], "no valid email address"))
                        continue
                    if not name:
                        skipped.append((number, line[:80], "no name"))
                    elif email.lower() in seen:
                        skipped.append((number, line[:80], "listed twice"))
                    elif taken(email):
                        skipped.append((number, line[:80], taken(email)))
                    elif len(made) >= 300:
                        skipped.append(
                            (number, line[:80], "over the limit of 300 in one upload")
                        )
                    else:
                        seen.add(email.lower())
                        made.append(invite_lecturer(request, name, email))
                many = BulkForm(prefix="many")
        if made:
            audit(u, "lecturers_invited", "%s: %d" % (dept.name, len(made)))
    lecturers = (
        Person.objects.filter(department=dept, role="lecturer")
        .annotate(teaches=Count("teaching"))
        .order_by("last_name", "first_name")
    )
    students = (
        Person.objects.filter(department=dept, role="student")
        .annotate(taking=Count("enrolled"))
        .order_by("level", "last_name", "first_name")
    )
    students_invited = open_invitations(department=dept, role="student").order_by(
        "level", "name"
    )
    if request.GET.get("format") == "students":
        out = io.StringIO()
        sheet = csv.writer(out)
        sheet.writerow(["Student", "Email", "Registration number", "Level", "Status", "Courses"])
        for s in students:
            sheet.writerow(
                [s.label, s.email, s.student_id, s.level,
                 "Registered" if s.activated else "Registered, deactivated", s.taking]
            )
        for i in students_invited:
            sheet.writerow([i.name, i.email, i.student_id, i.level, "Invited, not yet registered", i.courses.count()])
        response = HttpResponse(out.getvalue(), content_type="text/csv; charset=utf-8")
        response["Content-Disposition"] = 'attachment; filename="student list.csv"'
        audit(u, "student_list_downloaded", dept.name)
        return response
    return render(
        request,
        "campus/department.html",
        {
            "department": dept,
            "tab": "desk",
            "one": one,
            "many": many,
            "made": made,
            "skipped": skipped,
            "student_one": student_one,
            "student_many": student_many,
            "listed": listed,
            "skipped_students": skipped_students,
            "students": students,
            "students_invited": students_invited,
            "copy_students": "\n".join(
                "%s, %s, %s, %s" % (i.name, i.email, i.student_id, link)
                for i, link, _ in listed
            ),
            "copy": "\n".join(
                "%s, %s, %s" % (i.name, i.email, link) for i, link, _ in made
            ),
            "waiting": waiting,
            "lecturers": lecturers,
            "courses": Course.objects.filter(
                Q(department=dept) | Q(lecturer__department=dept),
                institution_id=u.institution_id,
            )
            .select_related("lecturer")
            .annotate(
                size=Count("students", distinct=True),
                pending=Count(
                    "students", filter=Q(students__activated=False), distinct=True
                ),
            )
            .order_by("code"),
            "mail": bool(settings.EMAIL_HOST),
        },
        status=400
        if (
            request.method == "POST"
            and not made
            and not skipped
            and not listed
            and not skipped_students
        )
        else 200,
    )


@login_required
def display(request):
    """Accessibility settings for the pages that do not load the full app."""
    return render(request, "campus/display.html", {"tab": "display"})


def install(request):
    return render(request, "campus/install.html", {"tab": "install"})


# ------------------------------------------------ guide and free books

BOOKS = "pdf epub docx odt rtf txt htm html brf mp3 m4a zip".split()


def guide(request):
    """How a blind or low-vision person uses Learn App. Open to everyone."""
    return render(request, "campus/guide.html", {"tab": "guide"})


def reader(view):
    """Every signed-in person: students, lecturers, Heads of Department
    and administrators."""

    @wraps(view)
    @login_required
    def inner(request, *args, **kwargs):
        u = request.user
        if not u.institution_id and not u.is_superuser:
            raise Http404
        return view(request, *args, **kwargs)

    return inner


def may_add_books(u):
    return u.is_superuser or u.role in ("lecturer", "hod", "dean", "institution")


def shelf(u):
    found = Resource.objects.filter(withdrawn=False)
    if not u.is_superuser:
        found = found.filter(
            Q(institution=None) | Q(institution_id=u.institution_id)
        )
    return found


class BookForm(Plain):
    title = forms.CharField(max_length=180)
    author = forms.CharField(label="Author or publisher", max_length=180, required=False)
    kind = forms.ChoiceField(choices=Resource.KINDS)
    subject = forms.CharField(max_length=120, required=False)
    about = forms.CharField(
        label="What it offers",
        max_length=2000,
        widget=forms.Textarea(attrs={"rows": 4}),
        help_text="Two or three plain sentences. Students hear this before they open it.",
    )
    file = forms.FileField(
        label="Book file",
        required=False,
        help_text=(
            "EPUB, Word, plain text, web page, braille (BRF), MP3 audio or PDF. "
            "Avoid scanned pages: a screen reader cannot read a picture of text."
        ),
    )
    link = forms.URLField(
        label="Or a link to the free book",
        max_length=500,
        required=False,
        assume_scheme="https",
    )
    formats = forms.CharField(
        max_length=200,
        required=False,
        help_text="For a link: the formats offered, for example web pages, PDF, EPUB.",
    )
    licence = forms.CharField(
        label="Why it is free to share",
        max_length=200,
        help_text=(
            "For example: public domain, Creative Commons Attribution, "
            "or my own work."
        ),
    )
    confirm = forms.BooleanField(
        label=(
            "I confirm that this book may be shared freely: it is in the public "
            "domain, it has an open licence, or it is my own work."
        ),
        error_messages={
            "required": "Confirm that the book may be shared freely. Books under "
            "ordinary copyright must not be added."
        },
    )

    def clean(self):
        data = super().clean()
        upload, link = data.get("file"), data.get("link")
        if bool(upload) == bool(link):
            raise ValidationError("Give either a book file or a link, not both.")
        if link and not link.startswith("https://"):
            self.add_error("link", "Use a link that starts with https://")
        if upload:
            if ending(upload) not in BOOKS:
                self.add_error(
                    "file",
                    "Use an EPUB, Word, text, web page, BRF, MP3, ZIP or PDF file.",
                )
            elif upload.size > settings.BOOK_MAX_MB * 1000000:
                self.add_error(
                    "file",
                    "The file is larger than %d MB. Give a link instead."
                    % settings.BOOK_MAX_MB,
                )
        return data


@reader
def books(request):
    u = request.user
    q = (request.GET.get("q") or "").strip()[:80]
    kind = request.GET.get("kind") or ""
    found = shelf(u).select_related("institution")
    if q:
        found = found.filter(
            Q(title__icontains=q)
            | Q(author__icontains=q)
            | Q(subject__icontains=q)
            | Q(about__icontains=q)
        )
    if kind in dict(Resource.KINDS):
        found = found.filter(kind=kind)
    else:
        kind = ""
    found = list(found)
    for r in found:
        r.mine = u.is_superuser or r.added_by_id == u.id
        r.ending = Path(r.file.name).suffix[1:].upper() if r.file else ""
        try:
            r.megabytes = max(round(r.file.size / 1000000, 1), 0.1) if r.file else 0
        except OSError:
            r.megabytes = 0
    return render(
        request,
        "campus/books.html",
        {
            "tab": "books",
            "shared": [r for r in found if not r.institution_id],
            "local": [r for r in found if r.institution_id],
            "count": len(found),
            "q": q,
            "kind": kind,
            "kinds": Resource.KINDS,
            "searched": bool(q or kind),
            "may_add": may_add_books(u),
        },
    )


@reader
@require_http_methods(["GET", "POST"])
def book_new(request):
    u = request.user
    if not may_add_books(u):
        raise Http404
    form = BookForm(request.POST or None, request.FILES or None)
    if request.method == "POST" and form.is_valid() and not slow(request, "upload"):
        d = form.cleaned_data
        upload = d["file"]
        r = Resource.objects.create(
            title=d["title"],
            author=d["author"],
            kind=d["kind"],
            subject=d["subject"],
            about=d["about"],
            formats=d["formats"] or (ending(upload).upper() if upload else ""),
            licence=d["licence"],
            link=d["link"] or "",
            file=upload or "",
            institution=None if u.is_superuser else u.institution,
            added_by=u,
        )
        audit(u, "book_added", r.title)
        messages.success(request, "“%s” was added to Free books." % r.title)
        return redirect("/books/")
    return render(
        request,
        "campus/form.html",
        {
            "tab": "books",
            "form": form,
            "heading": "Add a free book",
            "action": "Add to Free books",
            "back": "/books/",
            "files": True,
            "note": (
                "Add only books that may be shared freely. %s Uploads may be up "
                "to %d MB."
                % (
                    "Every institution on Learn App will see it."
                    if u.is_superuser
                    else "People at %s will see it." % u.institution,
                    settings.BOOK_MAX_MB,
                )
            ),
        },
    )


@reader
def book_file(request, item):
    r = get_object_or_404(shelf(request.user), pk=item)
    if not r.file:
        raise Http404
    return stream(request, r.file, download=r.title + Path(r.file.name).suffix)


@reader
@require_POST
def book_remove(request, item):
    u = request.user
    r = get_object_or_404(shelf(u), pk=item)
    if not (u.is_superuser or r.added_by_id == u.id):
        raise Http404
    title = r.title
    if r.file:
        r.file.delete(save=False)
    r.delete()
    audit(u, "book_removed", title)
    messages.success(request, "“%s” was removed from Free books." % title)
    return redirect("/books/")


# ------------------------------------------------ public help pages


def help_index(request):
    return render(request, "campus/help.html", {"tab": "help"})


def manual(request, who):
    if who not in ("students", "lecturers", "administrators"):
        raise Http404
    return render(request, "campus/manual_%s.html" % who, {"tab": "help"})


# ------------------------------------------------ offline copies


def offline(request):
    """Copies saved on this device. The page holds no personal data: the list
    is drawn on the device from what was saved there."""
    return render(request, "campus/offline.html")


def service_worker(request):
    body = (Path(settings.BASE_DIR) / "static" / "sw.js").read_text()
    response = HttpResponse(body, content_type="text/javascript; charset=utf-8")
    response["Service-Worker-Allowed"] = "/"
    return response


@member
def reading_offline(request, pk, item):
    """One reading as data, for the device to keep as an offline copy."""
    from django.http import JsonResponse
    from .views import materials

    c, teaches = course_of(request, pk)
    b = get_object_or_404(materials(request.user).filter(course=c), pk=item)
    return JsonResponse(
        {
            "title": b.title,
            "course": "%s %s" % (c.code, c.title),
            "sections": [
                {"heading": s.get("heading", ""), "text": s.get("text", "")}
                for s in b.sections
            ],
        }
    )


# ------------------------------------------------ class register


class StudentInviteForm(Plain):
    name = forms.CharField(label="Student's full name", max_length=120)
    email = forms.EmailField(label="Student's email address", max_length=254)
    student_id = forms.CharField(
        label="Student registration number",
        max_length=40,
        help_text="The matriculation or registration number. The student must "
        "type the same number to create the account.",
    )


@login_required
@require_http_methods(["GET", "POST"])
def class_register(request, pk):
    """The record of who is in a course, for its lecturer and for the Head of
    Department: registration number, email, status and who activated."""
    from .models import clean_id
    from .views import invite_link, send_invitation, student_invite_problem

    u = request.user
    if u.is_superuser or not u.institution_id:
        raise Http404
    c = get_object_or_404(
        Course.objects.select_related("lecturer", "department"),
        pk=pk,
        institution_id=u.institution_id,
    )
    teaches = u.role == "lecturer" and c.lecturer_id == u.id
    heads = (
        u.role == "hod"
        and u.department_id
        and u.department_id in (c.department_id, c.lecturer.department_id)
    )
    if not (teaches or heads):
        raise Http404
    here = "/c/%d/register/" % c.pk
    form, made = StudentInviteForm(), None
    # The department's student list, kept by the Head of Department. The
    # lecturer picks from it the students who take this course.
    home = [d for d in (c.department_id, c.lecturer.department_id) if d]
    pool = (
        Person.objects.filter(
            role="student", institution_id=u.institution_id, department_id__in=home
        )
        .exclude(enrolled=c)
        .order_by("level", "last_name", "first_name")
    )
    pool_invited = (
        open_invitations(role="student", department_id__in=home)
        .exclude(courses=c)
        .exclude(course=c)
        .order_by("level", "name")
    )
    if request.method == "POST":
        do = request.POST.get("do")
        if do in ("activate", "deactivate"):
            s = get_object_or_404(
                c.students.filter(role="student"), pk=request.POST.get("student")
            )
            s.activated = do == "activate"
            s.activated_by = u if s.activated else None
            s.activated_at = timezone.now() if s.activated else None
            s.save(update_fields=["activated", "activated_by", "activated_at"])
            audit(u, "student_" + do + "d", "%s %s" % (c.code, s.student_id))
            messages.success(
                request,
                "%s is now active." % s.label
                if s.activated
                else "%s is deactivated and cannot use Learn App until activated again."
                % s.label,
            )
            return redirect(here)
        if do == "enrol" and teaches:
            people = pool.filter(pk__in=request.POST.getlist("student"))
            invites = pool_invited.filter(pk__in=request.POST.getlist("invitation"))
            count = 0
            for s in people:
                c.students.add(s)
                count += 1
            for i in invites:
                i.courses.add(c)
                count += 1
            if count:
                audit(u, "students_enrolled", "%s: %d" % (c.code, count))
                messages.success(
                    request,
                    "%d student%s added to %s from the department list."
                    % (count, "" if count == 1 else "s", c.code),
                )
            else:
                messages.error(request, "Tick at least one student to add.")
            return redirect(here)
        if do == "remove" and teaches:
            s = get_object_or_404(c.students, pk=request.POST.get("student"))
            c.students.remove(s)
            audit(u, "student_removed", "%s %s" % (c.code, s.student_id))
            messages.success(request, "%s was removed from %s." % (s.label, c.code))
            return redirect(here)
        if do == "cancel" and teaches:
            for i in open_invitations(pk=request.POST.get("invitation") or 0, courses=c):
                i.courses.remove(c)
            Invitation.objects.filter(
                pk=request.POST.get("invitation") or 0, course=c, used_at=None
            ).update(revoked=True)
            audit(u, "invitation_cancelled")
            messages.success(request, "Invitation cancelled.")
            return redirect(here)
        if do == "invite" and teaches:
            form = StudentInviteForm(request.POST)
            if form.is_valid() and not slow(request, "invite"):
                d = form.cleaned_data
                number = clean_id(d["student_id"])
                problem = student_invite_problem(
                    u.institution, c, d["name"], d["email"], number
                )
                if problem:
                    form.add_error(None, problem)
                else:
                    invite, token = Invitation.issue(
                        role="student",
                        institution=u.institution,
                        course=c,
                        name=d["name"],
                        email=d["email"],
                        student_id=number,
                        created_by=u,
                    )
                    link = invite_link(request, token)
                    made = (invite, link, send_invitation(invite, link))
                    audit(u, "student_invited", "%s %s" % (c.code, number))
                    form = StudentInviteForm()
    students = list(
        c.students.select_related("activated_by").order_by("last_name", "first_name")
    )
    invited = list(
        Invitation.objects.filter(
            Q(course=c) | Q(courses=c),
            used_at=None,
            revoked=False,
            expires__gt=timezone.now(),
        ).distinct()
    )
    level = (request.GET.get("level") or "").strip()[:20]
    levels = sorted(
        {x for x in pool.values_list("level", flat=True) if x}
        | {x for x in pool_invited.values_list("level", flat=True) if x}
    )
    if level:
        pool, pool_invited = pool.filter(level=level), pool_invited.filter(level=level)
    if request.GET.get("format") == "csv":
        out = io.StringIO()
        sheet = csv.writer(out)
        sheet.writerow(
            ["Student", "Registration number", "Email", "Username", "Status",
             "Activated by", "Activated on", "Account created"]
        )
        for s in students:
            sheet.writerow(
                [
                    s.label,
                    s.student_id,
                    s.email,
                    s.username,
                    "Active" if s.activated else "Waiting for activation",
                    s.activated_by.label if s.activated_by else "",
                    timezone.localtime(s.activated_at).strftime("%Y-%m-%d %H:%M")
                    if s.activated_at
                    else "",
                    timezone.localtime(s.date_joined).strftime("%Y-%m-%d"),
                ]
            )
        for i in invited:
            sheet.writerow(
                [i.name, i.student_id, i.email, "", "Invited, not yet registered", "", "", ""]
            )
        response = HttpResponse(out.getvalue(), content_type="text/csv; charset=utf-8")
        response["Content-Disposition"] = 'attachment; filename="%s register.csv"' % (
            re.sub(r"[^A-Za-z0-9 -]", "", c.code) or "course"
        )
        audit(u, "register_downloaded", c.code)
        return response
    return render(
        request,
        "campus/register.html",
        {
            "course": c if teaches else None,
            "shown": c,
            "tab": "register" if teaches else "department",
            "teaches": teaches,
            "students": students,
            "invited": invited,
            "waiting": sum(1 for s in students if not s.activated),
            "form": form,
            "made": made,
            "pool": pool[:400] if teaches else [],
            "pool_invited": pool_invited[:400] if teaches else [],
            "levels": levels,
            "level": level,
        },
        status=400 if form.errors else 200,
    )


# ------------------------------------------------ downloadable manuals

DOWNLOADS = {
    "students": ("campus/manual_students.html", "Learn App Student Manual"),
    "lecturers": ("campus/manual_lecturers.html", "Learn App Lecturer Manual"),
    "guide": ("campus/guide.html", "Learn App Guide for Blind Users"),
    "administrators": (
        "campus/manual_administrators.html",
        "Learn App Manual for Institutions Faculties and Departments",
    ),
}
PAGE_STYLE = (
    "body{font:1.05rem/1.6 system-ui,Segoe UI,Roboto,Arial,sans-serif;max-width:44rem;"
    "margin:0 auto;padding:1rem;color:#12211d;background:#fff}h1{font-size:1.7rem;"
    "line-height:1.25}h2{font-size:1.3rem;margin-top:2rem;border-top:1px solid #cfd8d5;"
    "padding-top:1rem}h3{font-size:1.1rem}a{color:#00634f}kbd{border:1px solid #9aa8a4;"
    "border-radius:4px;padding:0 .3em;font:inherit}dt{font-weight:700;margin-top:.8rem}"
    "dd{margin:0}li{margin:.25rem 0}.meta{color:#44514d}"
)


def manual_download(request, who, kind):
    """A manual or the guide as a file to keep: PDF, or one small web page
    that opens without internet and reads well with a screen reader."""
    from django.template.loader import render_to_string

    if who not in DOWNLOADS or kind not in ("pdf", "web"):
        raise Http404
    template, name = DOWNLOADS[who]
    if kind == "pdf":
        path = Path(settings.BASE_DIR) / "docs" / "manuals" / (name.replace(" ", "_") + ".pdf")
        if not path.exists():
            raise Http404
        response = FileResponse(open(path, "rb"), content_type="application/pdf")
        response["Content-Disposition"] = 'attachment; filename="%s.pdf"' % name
        return response
    html = render_to_string(template, {"tab": "help"}, request=request)
    body = re.search(r"<main[^>]*>(.*)</main>", html, re.S).group(1)
    # Leave out the buttons and links that only make sense on the site.
    body = re.sub(r'<(p|div|nav)[^>]*class="[^"]*noprint[^"]*"[^>]*>.*?</\1>', "", body, flags=re.S)
    body = re.sub(r'<div class="notices".*?</div>', "", body, flags=re.S)
    body = re.sub(r"<p class=\"notice\" data-slow hidden>.*?</p>", "", body, flags=re.S)
    address = "https://%s" % (settings.SITE_HOST or request.get_host())
    body = re.sub(r'href="/(?!/)', 'href="%s/' % address, body)
    title = re.search(r"<h1[^>]*>(.*?)</h1>", body, re.S).group(1)
    page = (
        '<!doctype html>\n<html lang="en-NG"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width, initial-scale=1">'
        "<title>%s</title><style>%s</style></head><body><main>%s</main>"
        '<footer><p class="meta">Learn App · %s · Powered by Newsoft</p></footer>'
        "</body></html>\n" % (re.sub(r"<[^>]+>", "", title), PAGE_STYLE, body, address)
    )
    response = HttpResponse(page, content_type="text/html; charset=utf-8")
    response["Content-Disposition"] = 'attachment; filename="%s.html"' % name
    return response
