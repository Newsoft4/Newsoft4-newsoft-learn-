"""Terms of use, reports and blocking.

Google Play asks for these in any app where people can write to each other,
and they are useful to every student and lecturer whichever way they sign in.
"""

from django import forms
from django.conf import settings
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.mail import send_mail
from django.db import transaction
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_http_methods

from .campus import member, slow
from .models import Block, Message, Person, Post, Report, Topic, audit

REMOVED = "This message was removed after a report."


@require_http_methods(["GET", "POST"])
def terms(request):
    u = request.user
    asked = u.is_authenticated and u.terms_version != settings.TERMS_VERSION
    error = ""
    if request.method == "POST":
        if not u.is_authenticated:
            raise Http404
        if request.POST.get("accept") == "yes":
            Person.objects.filter(pk=u.pk).update(
                terms_version=settings.TERMS_VERSION, terms_at=timezone.now()
            )
            audit(u, "terms_accepted", settings.TERMS_VERSION)
            return redirect("/")
        error = "Tick the box to accept the terms, or sign out."
    return render(
        request,
        "terms.html",
        {"asked": asked, "error": error},
        status=400 if error else 200,
    )


def find(u, kind, pk):
    """What is being reported or blocked, only if this person can see it."""
    from .views import conversations, courses

    if kind == "course":
        c = get_object_or_404(courses(u), pk=pk)
        found = dict(person=c.lecturer, course=c, back="/c/%d/" % c.pk)
    elif kind == "topic":
        t = get_object_or_404(Topic, pk=pk, course__in=courses(u))
        found = dict(
            person=t.author, course=t.course, topic=t,
            excerpt="%s\n\n%s" % (t.title, t.body),
            back="/c/%d/discussions/%d/" % (t.course_id, t.pk),
        )
    elif kind == "post":
        p = get_object_or_404(Post, pk=pk, removed=False, topic__course__in=courses(u))
        found = dict(
            person=p.author, course=p.topic.course, post=p, excerpt=p.body,
            back="/c/%d/discussions/%d/" % (p.topic.course_id, p.topic_id),
        )
    elif kind == "message":
        m = get_object_or_404(Message, pk=pk, thread__in=conversations(u))
        found = dict(
            person=m.author, course=m.thread.material.course, message=m,
            excerpt=m.text, back="/text/messages/%d/" % m.thread_id,
        )
    elif kind == "thread":
        t = get_object_or_404(conversations(u), pk=pk)
        c = t.material.course
        found = dict(
            person=t.student if u.pk == c.lecturer_id else c.lecturer,
            course=c, back="/text/messages/%d/" % t.pk,
        )
    else:
        raise Http404
    if found["person"].pk == u.pk:
        raise Http404
    return found


class ReportForm(forms.Form):
    about = forms.ChoiceField(
        label="What are you reporting?", choices=Report.ABOUT, initial="content",
    )
    reason = forms.ChoiceField(
        label="What is wrong?", choices=[("", "Choose a reason")] + Report.REASONS
    )
    note = forms.CharField(
        label="Anything else we should know (optional)", max_length=2000,
        required=False, widget=forms.Textarea(attrs={"rows": 4}),
    )


@member
@require_http_methods(["GET", "POST"])
def report(request, kind, pk):
    if kind == "thread":
        raise Http404
    u = request.user
    found = find(u, kind, pk)
    form = ReportForm(request.POST or None)
    if request.method == "POST" and form.is_valid() and not slow(request, "report"):
        r = Report.objects.create(
            institution=u.institution, reporter=u,
            **{k: v for k, v in found.items() if k != "back"},
            **form.cleaned_data,
        )
        audit(u, "reported", "report %d" % r.pk)
        if settings.EMAIL_HOST:
            # No names or words from the report travel by email.
            send_mail(
                "Learn App: a new report to review",
                "Report %d at %s: %s.\n\nSign in to Learn App administration to "
                "review it." % (r.pk, u.institution, r.get_reason_display()),
                None, [settings.ADMIN_EMAIL], fail_silently=True,
            )
        messages.success(
            request,
            "Thank you. Your report was sent and will be reviewed. The person is "
            "not told who reported them. You can also block them.",
        )
        return redirect(found["back"])
    return render(
        request, "campus/report.html",
        dict(form=form, tab="help", kind=kind, pk=pk, **{
            k: found.get(k) for k in ("person", "excerpt", "back")
        }),
    )


@member
@require_http_methods(["GET", "POST"])
def block(request, kind, pk):
    u = request.user
    found = find(u, kind, pk)
    if request.method == "POST" and not slow(request, "block"):
        Block.objects.get_or_create(owner=u, person=found["person"])
        audit(u, "blocked_person")
        messages.success(
            request, "You have blocked %s. You can undo this here." % found["person"].label
        )
        return redirect("/blocked/")
    return render(
        request, "campus/block.html",
        dict(tab="help", person=found["person"], back=found["back"]),
    )


@member
@require_http_methods(["GET", "POST"])
def blocked(request):
    mine = Block.objects.filter(owner=request.user).select_related("person")
    if request.method == "POST":
        row = get_object_or_404(mine, pk=request.POST.get("block") or 0)
        name = row.person.label
        row.delete()
        messages.success(request, "%s is no longer blocked." % name)
        return redirect("/blocked/")
    return render(request, "campus/blocked.html", dict(tab="help", rows=mine))


@login_required
@require_http_methods(["GET", "POST"])
def reports(request):
    """Learn App administrators see every report; an institution administrator
    sees those from the institution."""
    u = request.user
    if u.is_superuser:
        rows = Report.objects.all()
    elif u.role == "institution" and u.institution_id:
        rows = Report.objects.filter(institution=u.institution)
    else:
        raise Http404
    if request.method == "POST":
        try:
            pk = int(request.POST.get("report", ""))
        except ValueError:
            raise Http404
        with transaction.atomic():
            r = get_object_or_404(rows.filter(closed=None), pk=pk)
            do = request.POST.get("do")
            if do == "remove" and (r.topic or r.post or r.message):
                if r.post:
                    Post.objects.filter(pk=r.post_id).update(removed=True)
                elif r.message:
                    Message.objects.filter(pk=r.message_id).update(text=REMOVED)
                else:
                    # Replies by other people stay readable.
                    Topic.objects.filter(pk=r.topic_id).update(
                        title="Removed topic", closed=True,
                        body="This topic was removed after a report.",
                    )
                outcome = "Content removed"
            elif (
                do == "suspend" and r.person
                and not r.person.is_superuser and r.person_id != u.pk
                and r.person.institution_id == r.institution_id
            ):
                Person.objects.filter(pk=r.person_id).update(is_active=False)
                outcome = "Account suspended"
            elif do == "close":
                outcome = "No action needed"
            else:
                raise Http404
            r.closed, r.closed_by, r.outcome = timezone.now(), u, outcome
            r.save(update_fields=["closed", "closed_by", "outcome"])
            audit(u, "report_closed", "report %d: %s" % (r.pk, outcome))
        messages.success(request, "Report %d: %s." % (r.pk, outcome.lower()))
        return redirect("/reports/")
    rows = rows.select_related("person", "reporter", "course", "institution")
    return render(
        request, "campus/reports.html",
        dict(tab="reports", open=rows.filter(closed=None), done=rows.exclude(closed=None)[:50]),
    )
