import hashlib
import json
import re
import secrets
import subprocess
import sys
from datetime import timedelta
from pathlib import Path

from django.conf import settings
from django.contrib.auth import login
from django.contrib.auth import views as auth_views
from django.contrib.auth.forms import BaseUserCreationForm
from django.core.mail import send_mail
from django.contrib.auth.decorators import login_required
from django.core.cache import cache, caches
from django.core.exceptions import ValidationError
from django.core.validators import validate_email
from django.db import IntegrityError, connection, transaction
from django.db.models import Count, Exists, F, OuterRef, Q, Subquery
from django.http import Http404, HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.csrf import ensure_csrf_cookie
from django.views.decorators.http import require_http_methods, require_POST

from .models import clean_id
from .models import (
    Block,
    Attendance,
    AuditEvent,
    Course,
    Institution,
    Invitation,
    Material,
    Message,
    Person,
    Post,
    Progress,
    Submission,
    Topic,
    Thread,
    audit,
    invitation,
)
from .seed import sample_class

# Hourly limits per account. They slow abuse of messages, join codes, document
# conversion and speech without getting in the way of ordinary study.
LIMITS = {
    "ask": 30,
    "reply": 90,
    "join": 12,
    "create": 12,
    "import": 30,
    "publish": 40,
    "revise": 60,
    "export": 6,
    "invite": 80,
    "bulk": 10,
    "post": 120,
    "upload": 20,
    "submit": 40,
    "report": 20,
    "block": 60,
    "speech": 900,
}
SLOW = "You have reached the hourly limit for this action. Try again later."


def throttled(u, action):
    limit = LIMITS.get(action)
    if not limit:
        return False
    key = "rate:%s:%s" % (action, u.pk)
    cache.add(key, 0, 3600)
    try:
        return cache.incr(key) > limit
    except ValueError:
        cache.set(key, 1, 3600)
        return False


def courses(u):
    if not u.institution_id or u.is_superuser:
        return Course.objects.none()
    base = Course.objects.filter(
        institution=u.institution,
        lecturer__institution=u.institution,
        lecturer__role="lecturer",
        lecturer__is_active=True,
    )
    return (
        base.filter(lecturer=u) if u.role == "lecturer" else base.filter(students=u)
    ).select_related("lecturer")


def materials(u):
    qs = Material.objects.filter(course__in=courses(u)).select_related(
        "course__lecturer"
    )
    return qs if u.role == "lecturer" else qs.filter(withdrawn=False)


def conversations(u):
    # Re-check both participants, membership, course and institution on every access.
    qs = Thread.objects.filter(
        material__course__in=courses(u),
        material__withdrawn=False,
        student__is_active=True,
        student__institution_id=u.institution_id,
        student__role="student",
        material__course__students=F("student_id"),
    ).select_related("material__course__lecturer", "student")
    return qs if u.role == "lecturer" else qs.filter(student=u)


def summary(u):
    teacher = u.role == "lecturer"
    cs = [
        dict(
            id=c.id,
            code=c.code,
            title=c.title,
            teacher=c.lecturer.label,
            **({"invite": c.invite} if teacher else {}),
        )
        for c in courses(u).order_by("code")
    ]
    progress = {
        p.material_id: p
        for p in Progress.objects.filter(student=u, material__course__in=courses(u))
    }
    reach = {}
    if teacher:
        # Totals only, for students who are still enrolled. No per-student tracking.
        for row in (
            Progress.objects.filter(
                material__course__in=courses(u),
                material__course__students=F("student_id"),
            )
            .values("material")
            .annotate(opened=Count("id"), done=Count("id", filter=Q(finished=True)))
        ):
            reach[row["material"]] = {"opened": row["opened"], "done": row["done"]}
        sizes = dict(courses(u).annotate(n=Count("students")).values_list("id", "n"))
        for c in cs:
            c["students"] = sizes.get(c["id"], 0)
    books = []
    for b in materials(u).defer("sections").order_by("-published"):
        p = progress.get(b.id)
        books.append(
            dict(
                id=b.id,
                title=b.title,
                course=b.course_id,
                count=b.count,
                withdrawn=b.withdrawn,
                revised=b.revised,
                **(reach.get(b.id, {"opened": 0, "done": 0}) if teacher else {}),
                section=p.section if p else 0,
                bookmark=p.bookmark if p else None,
                finished=p.finished if p else False,
                touched=p.touched if p else None,
            )
        )
    ms = Message.objects.filter(thread=OuterRef("pk")).order_by("-id")
    threads = []
    for t in (
        conversations(u)
        .defer("material__sections")
        .annotate(
            last=Subquery(ms.values("text")[:1]),
            updated=Subquery(ms.values("sent")[:1]),
            unread=Exists(ms.exclude(author=u).filter(seen=False)),
            last_author=Subquery(ms.values("author_id")[:1]),
        )
        .order_by("-updated")
    ):
        threads.append(
            dict(
                id=t.id,
                book=t.material_id,
                section=t.section,
                topic=t.topic,
                unread=t.unread,
                waiting=t.last_author != u.id,
                last=(t.last or "")[:220],
                updated=t.updated,
                person=t.student.label if teacher else t.material.course.lecturer.label,
            )
        )
    return dict(
        me=dict(
            name=u.label,
            role=u.role,
            school=str(u.institution or "Administration"),
            demo=settings.DEMO,
        ),
        courses=cs,
        books=books,
        threads=threads,
    )


def clean(data, key, size):
    value = data.get(key)
    if (
        not isinstance(value, str)
        or not value.strip()
        or len(value.strip()) > size
        or "\x00" in value
    ):
        raise ValueError(f"Provide {key} with 1 to {size} characters.")
    value.encode("utf-8")
    return value.strip()


def number(data, key, maximum=2147483647):
    n = data.get(key)
    if type(n) != int or not 0 <= n <= maximum:
        raise ValueError("Choose a valid " + key + ".")
    return n


def sections(body):
    parts = []
    for group in re.split(r"(?m)(?=^# +\S)", body):
        group = group.strip()
        if not group:
            continue
        if group.startswith("# "):
            heading, _, text = group.partition("\n")
            heading = heading[2:].strip()
        else:
            heading, text = "Introduction", group
        if len(heading) > 180 or not text.strip():
            raise ValueError(
                "Each heading needs a short title and at least one paragraph."
            )
        parts.append({"heading": heading, "text": text.strip()})
    if not 1 <= len(parts) <= 100:
        raise ValueError("Use between 1 and 100 sections.")
    return parts


def extract(request):
    file = request.FILES.get("file")
    suffix = Path(file.name).suffix.lower()[1:] if file else ""
    if suffix not in ["docx", "pdf", "txt"] or file.size > 5000000:
        raise ValueError("Choose a PDF, DOCX or UTF-8 TXT file up to 5 MB.")
    try:
        child = subprocess.run(
            [sys.executable, str(Path(__file__).with_name("extract.py")), suffix],
            input=file.read(),
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            timeout=12,
            env={"LANG": "C.UTF-8"},
            check=True,
        )
        return json.loads(child.stdout)
    except (subprocess.SubprocessError, json.JSONDecodeError):
        raise ValueError(
            "Could not read the file. Check its format and password protection. Use up to 60 PDF pages or paste checked text."
        )


def invite_link(request, token):
    path = "/invite/%s/" % token
    if settings.LIVE and settings.SITE_HOST:
        return "https://" + settings.SITE_HOST + path
    return request.build_absolute_uri(path)


def student_invite_problem(school, c, name, email, student_id):
    """Why a lecturer's invitation to a student cannot be made, or None."""
    if not name:
        return "Enter the student's name."
    if not email:
        return "Enter the student's email address."
    try:
        validate_email(email)
    except ValidationError:
        return "Enter a valid email address."
    if len(student_id) < 3:
        return "Enter the student's registration number."
    if Person.objects.filter(institution=school, student_id=student_id).exists():
        return (
            "A student with registration number %s already has an account. "
            "Give that student the course join code instead." % student_id
        )
    if Person.objects.filter(email__iexact=email).exists():
        return (
            "An account with this email address already exists. Give that "
            "student the course join code instead."
        )
    waiting = Invitation.objects.filter(
        institution=school, used_at=None, revoked=False, expires__gt=timezone.now()
    )
    if waiting.filter(student_id=student_id).exclude(course=c).exists():
        return (
            "Registration number %s already has a waiting invitation from "
            "another course." % student_id
        )
    # A new invitation for the same student in this course replaces the old one.
    waiting.filter(course=c, student_id=student_id).update(revoked=True)
    return None


def send_invitation(invite, link):
    """Email the link when a mail server is configured. Returns True if sent."""
    if not (invite.email and settings.EMAIL_HOST):
        return False
    place = str(invite.department or invite.institution or settings.APP_NAME)
    body = (
        "Hello%s,\n\nYou are invited to join Learn App as %s for %s.\n\n"
        "Open this private link to create your account. It works once and "
        "expires on %s.\n\n%s\n\nIf you did not expect this message, ignore it.\n\n"
        "Learn App\n%s\n"
        % (
            " " + invite.name if invite.name else "",
            invite.get_role_display().lower(),
            place,
            invite.expires.strftime("%d %B %Y"),
            link,
            settings.CONTACT["email"],
        )
    )
    return bool(
        send_mail(
            "Your invitation to Learn App",
            body,
            None,
            [invite.email],
            fail_silently=True,
        )
    )


def not_blocked(student, lecturer):
    """Neither person can send to the other once either has blocked the other."""
    if Block.objects.filter(
        Q(owner=student, person=lecturer) | Q(owner=lecturer, person=student)
    ).exists():
        raise ValueError(
            "Messages between you and this person are switched off. Your department "
            "can help if you need another way to ask."
        )


def start_thread(u, b, index, text):
    not_blocked(u, b.course.lecturer)
    with transaction.atomic():
        t = Thread.objects.create(
            student=u, material=b, section=index, topic=b.sections[index]["heading"]
        )
        Message.objects.create(thread=t, author=u, text=text)
    return t


def export(u):
    """A person's own records, for a data subject access request."""
    own = Message.objects.filter(author=u).select_related("thread__material")
    return {
        "profile": dict(
            name=u.label,
            username=u.username,
            role=u.role,
            institution=str(u.institution),
            joined=u.date_joined,
            lastSignIn=u.last_login,
        ),
        "courses": [dict(code=c.code, title=c.title) for c in courses(u)],
        "reading": [
            dict(
                title=p.material.title,
                section=p.section + 1,
                bookmark=None if p.bookmark is None else p.bookmark + 1,
                finished=p.finished,
                lastOpened=p.touched,
            )
            for p in Progress.objects.filter(student=u).select_related("material")
        ],
        "discussionPosts": [
            dict(course=t.course.code, topic=t.title, posted=t.created, text=t.body)
            for t in Topic.objects.filter(author=u).select_related("course")
        ]
        + [
            dict(
                course=p.topic.course.code,
                topic=p.topic.title,
                posted=p.created,
                text=p.body,
            )
            for p in Post.objects.filter(author=u, removed=False).select_related(
                "topic__course"
            )
        ],
        "assignments": [
            dict(
                course=x.assignment.course.code,
                assignment=x.assignment.title,
                handedIn=x.submitted,
                text=x.text,
                file=x.filename,
                mark=x.grade,
                outOf=x.assignment.points,
                feedback=x.feedback,
            )
            for x in Submission.objects.filter(student=u).select_related(
                "assignment__course"
            )
        ],
        "liveClasses": [
            dict(
                course=a.live.course.code,
                liveClass=a.live.title,
                present=a.present,
                joined=a.joined,
                reasonForAbsence=a.reason,
            )
            for a in Attendance.objects.filter(student=u).select_related("live__course")
        ],
        "messages": [
            dict(
                reading=m.thread.material.title,
                section=m.thread.topic,
                sent=m.sent,
                text=m.text,
            )
            for m in own
        ],
    }


def act(request, action):
    u = request.user
    teacher = u.role == "lecturer"
    if action == "import":
        if not teacher:
            raise Http404
        return extract(request)
    data = json.loads(request.body)
    if not isinstance(data, dict):
        raise ValueError("Send a form with valid fields.")
    if action == "visibility" and teacher:
        b = get_object_or_404(materials(u), pk=number(data, "book"))
        if not isinstance(data.get("withdrawn"), bool):
            raise ValueError("Choose a visibility setting.")
        b.withdrawn = data["withdrawn"]
        b.save(update_fields=["withdrawn"])
        audit(u, "reading_withdrawn" if b.withdrawn else "reading_restored", b.title)
        return {}
    if action == "invite" and teacher:
        c = get_object_or_404(courses(u), pk=number(data, "course"))
        name = str(data.get("name") or "").strip()[:120]
        email = str(data.get("email") or "").strip()[:254]
        student_id = clean_id(data.get("student_id"))
        problem = student_invite_problem(u.institution, c, name, email, student_id)
        if problem:
            raise ValueError(problem)
        if (
            Invitation.objects.filter(
                course=c, used_at=None, revoked=False, expires__gt=timezone.now()
            ).count()
            >= 500
        ):
            raise ValueError("This course has too many open invitations.")
        invite, token = Invitation.issue(
            role="student",
            institution=u.institution,
            course=c,
            name=name,
            email=email,
            student_id=student_id,
            created_by=u,
        )
        link = invite_link(request, token)
        audit(u, "student_invited", "%s %s" % (c.code, student_id))
        return {
            "link": link,
            "expires": invite.expires,
            "emailed": send_invitation(invite, link),
        }
    if action == "uninvite" and teacher:
        done = Invitation.objects.filter(
            pk=number(data, "invitation"),
            course__in=courses(u),
            used_at=None,
        ).update(revoked=True)
        if not done:
            raise Http404
        audit(u, "invitation_cancelled")
        return {}
    if action == "revise" and teacher:
        b = get_object_or_404(materials(u), pk=number(data, "book"))
        parts = sections(clean(data, "body", 120000))
        title = clean(data, "title", 150)
        last = len(parts) - 1
        with transaction.atomic():
            resized = b.count != len(parts)
            b.title, b.sections, b.count = title, parts, len(parts)
            b.revised = timezone.now()
            b.save(update_fields=["title", "sections", "count", "revised"])
            # Keep every saved place and question inside the corrected reading.
            Progress.objects.filter(material=b, section__gt=last).update(section=last)
            Progress.objects.filter(material=b, bookmark__gt=last).update(bookmark=None)
            Thread.objects.filter(material=b, section__gt=last).update(section=last)
            if resized:
                Progress.objects.filter(material=b).update(finished=False)
        audit(u, "reading_revised", title)
        return {}
    if action == "create" and teacher:
        code = clean(data, "code", 20).upper()
        if len(code) > 20:
            raise ValueError("Shorten the course code.")
        try:
            with transaction.atomic():
                obj = Course.objects.create(
                    institution=u.institution,
                    department=u.department,
                    lecturer=u,
                    code=code,
                    title=clean(data, "title", 150),
                )
        except IntegrityError:
            raise ValueError("You already teach a course with this code.")
        audit(u, "course_created", code)
        return {"course": obj.id}
    if action == "join" and not teacher:
        obj = Course.objects.filter(
            institution=u.institution,
            lecturer__institution=u.institution,
            lecturer__role="lecturer",
            lecturer__is_active=True,
            invite=clean(data, "code", 12).upper(),
        ).first()
        if not obj:
            raise ValueError(
                "Check the code with your lecturer. It must belong to your institution."
            )
        obj.students.add(u)
        audit(u, "course_joined", obj.code)
        return {"course": obj.id}
    if teacher and action in ("rotate", "remove", "publish"):
        obj = get_object_or_404(courses(u), pk=number(data, "course"))
        if action == "publish":
            parts = sections(clean(data, "body", 120000))
            b = Material.objects.create(
                course=obj,
                title=clean(data, "title", 150),
                sections=parts,
                count=len(parts),
            )
            audit(u, "reading_published", b.title)
            return {"book": b.id}
        with transaction.atomic():
            if action == "remove":
                gone = obj.students.filter(pk=number(data, "student")).first()
                obj.students.remove(number(data, "student"))
                audit(
                    u,
                    "student_removed",
                    obj.code + " · " + (gone.username if gone else "unknown"),
                )
            obj.invite = invitation()
            obj.save(update_fields=["invite"])
            audit(u, "join_code_changed", obj.code)
        return {}
    if action in ("progress", "ask") and not teacher:
        b = get_object_or_404(materials(u), pk=number(data, "book"))
        index = number(data, "section", b.count - 1)
        if action == "progress":
            update = {"section": index}
            if "bookmark" in data:
                update["bookmark"] = (
                    None
                    if data["bookmark"] is None
                    else number(data, "bookmark", b.count - 1)
                )
            if "finished" in data:
                update["finished"] = data["finished"] is True and index == b.count - 1
            Progress.objects.update_or_create(student=u, material=b, defaults=update)
            return {}
        return {"thread": start_thread(u, b, index, clean(data, "message", 3000)).id}
    if action in ("reply", "seen"):
        t = get_object_or_404(conversations(u), pk=number(data, "thread"))
        if action == "seen":
            t.messages.filter(pk__lte=number(data, "through")).exclude(author=u).update(
                seen=True
            )
        else:
            not_blocked(t.student, t.material.course.lecturer)
            Message.objects.create(
                thread=t, author=u, text=clean(data, "message", 3000)
            )
        return {}
    raise Http404


@require_http_methods(["GET", "POST"])
def api(request, action, pk=None):
    u = request.user
    if not u.is_authenticated:
        return JsonResponse(
            {"error": "Your session has ended. Sign in again."}, status=401
        )
    if not u.institution_id or u.is_superuser:
        return JsonResponse(
            {
                "error": "Ask your administrator to assign your learning account to an institution."
            },
            status=403,
        )
    if (request.method == "POST" or action == "export") and throttled(u, action):
        return JsonResponse({"error": SLOW}, status=429)
    try:
        if request.method == "POST" and pk is None:
            result = act(request, action)
        elif request.method == "GET" and action == "export" and pk is None:
            result = export(u)
            audit(u, "data_exported")
        elif request.method == "GET" and action == "unread":
            unread = Message.objects.filter(
                thread__in=conversations(u), seen=False
            ).exclude(author=u)
            result = {
                "total": unread.order_by().values("thread_id").distinct().count(),
                "latest": unread.order_by("-id").values_list("id", flat=True).first(),
            }
        elif request.method == "GET" and action == "state":
            result = summary(u)
        elif request.method == "GET" and action == "book":
            from .audio import segments

            parts = get_object_or_404(materials(u), pk=pk).sections
            result = {"sections": [dict(s, audioParts=len(segments(s))) for s in parts]}
        elif request.method == "GET" and action == "thread":
            t = get_object_or_404(conversations(u), pk=pk)
            result = {
                "messages": [
                    dict(id=m.id, mine=m.author_id == u.id, text=m.text, sent=m.sent)
                    for m in t.messages.all()
                ]
            }
        elif request.method == "GET" and action == "roster" and u.role == "lecturer":
            c = get_object_or_404(courses(u), pk=pk)
            result = {
                "people": [
                    dict(
                        id=p.id,
                        name=p.label,
                        user=p.username,
                        student_id=p.student_id,
                        active=p.activated,
                    )
                    for p in c.students.filter(institution=u.institution)
                ],
                "invited": [
                    dict(
                        id=i.id,
                        name=i.name or i.email,
                        student_id=i.student_id,
                        expires=i.expires,
                    )
                    for i in Invitation.objects.filter(
                        course=c,
                        used_at=None,
                        revoked=False,
                        expires__gt=timezone.now(),
                    )
                ],
            }
        else:
            raise Http404
        return JsonResponse(result, status=400 if "error" in result else 200)
    except Http404:
        return JsonResponse(
            {"error": "This item is unavailable for your account."}, status=404
        )
    except (ValueError, TypeError) as e:
        return JsonResponse(
            {
                "error": (
                    str(e) if type(e) == ValueError else "Check the form and try again."
                )
            },
            status=400,
        )


@ensure_csrf_cookie
def home(request):
    if not request.user.is_authenticated:
        if request.method != "GET":
            return redirect("/login/")
        from portal.middleware import inside

        if settings.DEMO or not inside(request):
            # The general public sees the sign-in page and nothing else.
            return SignIn.as_view()(request)
        # A person holding an invitation: what Learn App is and how it works.
        return render(request, "campus/welcome.html", {"tab": "welcome"})
    if request.user.is_superuser:
        return redirect("/admin/")
    if request.user.desk:
        return redirect(request.user.desk)
    return render(request, "index.html")


def learner(u):
    return bool(u.institution_id) and not u.is_superuser and not u.desk


@login_required
@require_http_methods(["GET", "POST"])
def plain(request, pk=None):
    """Reading without JavaScript, with a plain form for questions."""
    u = request.user
    book = get_object_or_404(materials(u), pk=pk) if pk else None
    error = ""
    if request.method == "POST":
        if not book or u.role != "student" or not learner(u):
            raise Http404
        try:
            if throttled(u, "ask"):
                raise ValueError(SLOW)
            index = int(request.POST.get("section", "")) - 1
            if not 0 <= index < book.count:
                raise ValueError("Choose a section.")
            t = start_thread(u, book, index, clean(request.POST, "message", 3000))
            return redirect("/text/messages/%d/" % t.pk)
        except ValueError as e:
            error = str(e) if str(e).endswith(".") else "Choose a section."
    return render(
        request,
        "plain.html",
        {
            "books": materials(u).defer("sections"),
            "book": book,
            "error": error,
            "draft": request.POST.get("message", ""),
            "can_ask": u.role == "student" and learner(u),
        },
        status=400 if error else 200,
    )


@login_required
@require_http_methods(["GET", "POST"])
def plain_messages(request, pk=None):
    """Conversations without JavaScript."""
    u = request.user
    if not learner(u):
        return redirect("/")
    if pk is None:
        if request.method == "POST":
            raise Http404
        return render(
            request,
            "plain_messages.html",
            {"threads": summary(u)["threads"], "teacher": u.role == "lecturer"},
        )
    t = get_object_or_404(conversations(u), pk=pk)
    error = ""
    if request.method == "POST":
        try:
            if throttled(u, "reply"):
                raise ValueError(SLOW)
            not_blocked(t.student, t.material.course.lecturer)
            Message.objects.create(
                thread=t, author=u, text=clean(request.POST, "message", 3000)
            )
            return redirect("/text/messages/%d/" % t.pk)
        except ValueError as e:
            error = str(e)
    messages = list(t.messages.select_related("author"))
    t.messages.exclude(author=u).update(seen=True)
    return render(
        request,
        "plain_messages.html",
        {
            "thread": t,
            "messages": [(m, m.author_id == u.id) for m in messages],
            "error": error,
            "draft": request.POST.get("message", "") if error else "",
        },
        status=400 if error else 200,
    )


def health(request):
    with connection.cursor() as c:
        c.execute("SELECT 1")
    return HttpResponse("OK", content_type="text/plain")


def openapi(request):
    """The API description, with this deployment's own address as the server."""
    spec = json.loads(
        (settings.BASE_DIR / "docs" / "Newsoft_Learn_API.json").read_text("utf-8")
    )
    if settings.SITE_HOST and settings.LIVE:
        spec["servers"] = [{"url": "https://" + settings.SITE_HOST}]
    return JsonResponse(spec)


def robots(request):
    return HttpResponse("User-agent: *\nDisallow: /\n", content_type="text/plain")


def privacy(request):
    return render(request, "privacy.html")


def account_deletion(request):
    return render(request, "account_deletion.html")


def assetlinks(request):
    """Tells Android that the Learn App on Google Play belongs to this site, so
    the app opens full screen and invitation links open inside it."""
    if not settings.ANDROID_CERT_SHA256:
        return JsonResponse([], safe=False)
    return JsonResponse(
        [
            {
                "relation": ["delegate_permission/common.handle_all_urls"],
                "target": {
                    "namespace": "android_app",
                    "package_name": settings.ANDROID_PACKAGE,
                    "sha256_cert_fingerprints": settings.ANDROID_CERT_SHA256,
                },
            }
        ],
        safe=False,
    )


def missing(request, exception=None):
    return render(
        request,
        "problem.html",
        {
            "title": "Page not found",
            "text": "This page does not exist or is unavailable for your account.",
        },
        status=404,
    )


def csrf_failure(request, reason=""):
    text = "Your session check failed. Refresh the page, then try again."
    if request.path.startswith("/api/"):
        return JsonResponse({"error": text}, status=403)
    return render(
        request, "problem.html", {"title": "Please try again", "text": text}, status=403
    )


class SignIn(auth_views.LoginView):
    template_name = "login.html"
    redirect_authenticated_user = True


class Forgot(auth_views.PasswordResetView):
    """Ask for a password-reset link by email. The answer is the same whether
    or not the address has an account, so that nobody can test addresses."""

    template_name = "forgot.html"
    email_template_name = "mail/reset.txt"
    subject_template_name = "mail/reset_subject.txt"
    success_url = "/password/forgot/sent/"

    def dispatch(self, request, *args, **kwargs):
        if settings.DEMO:
            raise Http404
        return super().dispatch(request, *args, **kwargs)

    def form_valid(self, form):
        email = form.cleaned_data["email"].strip().lower()
        where = self.request.META.get("REMOTE_ADDR", "")
        busy = False
        for key, limit in (("reset:to:" + email, 3), ("reset:from:" + where, 10)):
            cache.add(key, 0, 3600)
            try:
                busy = cache.incr(key) > limit or busy
            except ValueError:
                cache.set(key, 1, 3600)
        if settings.EMAIL_HOST and not busy:
            AuditEvent.objects.create(action="password_reset_requested")
            try:
                return super().form_valid(form)
            except Exception:
                # A mail fault must not reveal anything or lose the page.
                AuditEvent.objects.create(action="password_reset_mail_failed")
        return redirect(self.success_url)


def forgot_sent(request):
    return render(request, "forgot_sent.html")


class Reset(auth_views.PasswordResetConfirmView):
    template_name = "reset.html"
    success_url = "/password/reset/done/"

    def form_valid(self, form):
        from axes.models import AccessAttempt

        person = form.user
        response = super().form_valid(form)
        Person.objects.filter(pk=person.pk).update(must_change=False)
        # A person locked out by wrong attempts can sign in at once.
        for name in {person.username, person.email, person.student_id} - {""}:
            AccessAttempt.objects.filter(username__iexact=name).delete()
        audit(person, "password_reset")
        return response


def reset_done(request):
    return render(request, "reset_done.html")


class Password(auth_views.PasswordChangeView):
    template_name = "password.html"
    success_url = "/"

    def dispatch(self, request, *args, **kwargs):
        if settings.DEMO:
            raise Http404
        return super().dispatch(request, *args, **kwargs)

    def form_valid(self, form):
        response = super().form_valid(form)
        Person.objects.filter(pk=self.request.user.pk).update(must_change=False)
        audit(self.request.user, "password_changed")
        return response


class Join(BaseUserCreationForm):
    class Meta:
        model = Person
        fields = ("first_name", "last_name", "email", "username")

    def __init__(self, *args, fixed_email="", student_id="", school=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.student_id, self.school = student_id, school
        if student_id:
            from django import forms

            self.fields["registration"] = forms.CharField(
                label="Student registration number",
                max_length=40,
                help_text=(
                    "Type your own registration (matriculation) number. It must "
                    "match the number your lecturer entered."
                ),
            )
            self.order_fields(["registration"])
        for name in ("first_name", "last_name", "email"):
            self.fields[name].required = True
        self.fields["email"].help_text = "You can sign in with this address."
        self.fields["username"].help_text = (
            "A short name for signing in, without spaces. Letters, digits and @ . + - _ only."
        )
        self.fixed_email = fixed_email
        if fixed_email:
            # The invitation was issued to this address and it cannot be changed.
            self.fields["email"].disabled = True
            self.fields["email"].initial = fixed_email

    def clean_registration(self):
        typed = clean_id(self.cleaned_data["registration"])
        if typed.replace(" ", "") != self.student_id.replace(" ", ""):
            raise ValidationError(
                "This does not match the registration number on your invitation. "
                "Check it, or ask your lecturer to invite you again with the right number."
            )
        if Person.objects.filter(institution=self.school, student_id=self.student_id).exists():
            raise ValidationError(
                "This registration number already has an account. Sign in, or ask your lecturer."
            )
        return self.student_id

    def clean_email(self):
        email = (self.fixed_email or self.cleaned_data["email"]).strip()
        if Person.objects.filter(email__iexact=email).exists():
            raise ValidationError("An account with this email address already exists.")
        return email


@require_http_methods(["GET", "POST"])
def accept(request, token):
    """Create an account from a single-use invitation. There is no other sign-up."""
    if settings.DEMO:
        raise Http404
    invite = Invitation.find(token)
    if not invite:
        return render(
            request,
            "problem.html",
            {
                "title": "This invitation is not available",
                "text": "It may have been used already, cancelled or expired. Ask the person who invited you for a new one.",
            },
            status=404,
        )
    if invite.institution_id and not invite.institution.current():
        return render(
            request,
            "problem.html",
            {
                "title": "This institution is paused",
                "text": "Its subscription year has ended. Ask the institution to renew, then open this link again.",
            },
            status=403,
        )
    # A valid invitation opens the guide, manuals and notices in this browser.
    request.session["invited"] = True
    start = (
        Person(is_staff=True, is_superuser=True)
        if invite.role == "admin"
        else Person(
            role=invite.role,
            institution=invite.institution,
            faculty=invite.faculty,
            department=invite.department,
        )
    )
    form = Join(
        request.POST or None,
        instance=start,
        fixed_email=(
            invite.email
            if invite.role in ("admin", "hod", "dean", "institution")
            or invite.student_id
            else ""
        ),
        student_id=invite.student_id if invite.role == "student" else "",
        school=invite.institution,
        initial={"email": invite.email},
    )
    if request.method == "POST" and form.is_valid():
        with transaction.atomic():
            # Lock the invitation so that it cannot be used twice at once.
            locked = Invitation.objects.select_for_update().get(pk=invite.pk)
            if locked.used_at or locked.revoked:
                return redirect("/invite/%s/" % token)
            person = form.save(commit=False)
            if locked.role == "admin":
                person.is_staff = person.is_superuser = True
            else:
                person.role = locked.role
                person.institution = locked.institution
                person.faculty = locked.faculty or (
                    locked.department.faculty if locked.department_id else None
                )
                person.department = locked.department
            person.email = form.cleaned_data["email"]
            if locked.role == "student":
                person.student_id = locked.student_id
                person.level = locked.level
                # A student on the Head of Department's own list is active at
                # once: the list is the activation. A student invited by a
                # lecturer into a course waits for the lecturer or the Head of
                # Department to activate the account.
                listed = bool(
                    locked.created_by_id and locked.created_by.role == "hod"
                )
                person.activated = listed or not locked.course_id
                if listed:
                    person.activated_by = locked.created_by
                    person.activated_at = timezone.now()
            person.save()
            if locked.role == "student":
                if locked.course_id:
                    locked.course.students.add(person)
                for chosen in locked.courses.all():
                    chosen.students.add(person)
            locked.used_at, locked.used_by = timezone.now(), person
            locked.save(update_fields=["used_at", "used_by"])
            audit(person, "invitation_accepted", locked.role)
        login(request, person, backend="django.contrib.auth.backends.ModelBackend")
        return redirect("/")
    return render(request, "invite.html", {"form": form, "invite": invite})


def demo_remove(org):
    Course.objects.filter(institution=org).delete()
    Person.objects.filter(institution=org).delete()
    AuditEvent.objects.filter(institution=org).delete()
    org.delete()


@require_POST
def demo_enter(request):
    """Open the visitor's own fictional class. Available in demonstration mode only."""
    if not settings.DEMO:
        raise Http404
    role = request.POST.get("role")
    if role not in ("student", "lecturer"):
        raise Http404
    org = Institution.objects.filter(pk=request.session.get("demo_org") or 0).first()
    if not org:
        stale = AuditEvent.objects.filter(
            action="demo_started", when__lt=timezone.now() - timedelta(hours=24)
        ).values_list("institution_id", flat=True)
        for old in Institution.objects.filter(pk__in=list(stale)):
            demo_remove(old)
        if Institution.objects.count() >= 400:
            return render(
                request,
                "problem.html",
                {
                    "title": "The demonstration is busy",
                    "text": "Many people are trying Learn App right now. Try again in a few minutes.",
                },
                status=503,
            )
        tag = secrets.token_hex(3)
        with transaction.atomic():
            org = sample_class(
                "Example University, Nigeria (demo %s)" % tag.upper(), suffix="-" + tag
            )
            AuditEvent.objects.create(institution=org, action="demo_started")
    user = Person.objects.filter(institution=org, role=role).order_by("id").first()
    login(request, user, backend="django.contrib.auth.backends.ModelBackend")
    request.session["demo_org"] = org.pk
    return redirect("/")


@login_required
def speech(request, pk, section, part):
    from .audio import generate, segments

    b = get_object_or_404(materials(request.user), pk=pk)
    if section >= b.count:
        raise Http404
    parts = segments(b.sections[section])
    if part >= len(parts):
        raise Http404
    if throttled(request.user, "speech"):
        return HttpResponse(status=429)
    # Access is checked above on every request. The store holds only audio,
    # keyed by a hash of the passage, so repeated listening costs no conversion.
    store = caches["audio"]
    key = "speech:" + hashlib.sha256(parts[part].encode("utf-8")).hexdigest()
    sound = store.get(key)
    if not sound:
        try:
            sound = generate(parts[part])
        except subprocess.SubprocessError:
            return HttpResponse(status=503)
        store.set(key, sound)
    response = HttpResponse(sound, content_type="audio/mpeg")
    response["Content-Disposition"] = 'inline; filename="reading.mp3"'
    return response
