from django.conf import settings
from django.http import HttpResponse, JsonResponse
from django.http import HttpResponsePermanentRedirect
from django.shortcuts import redirect


class Headers:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        request.get_host()
        size = int(request.META.get("CONTENT_LENGTH") or 0)
        limit = 5.5
        if request.path.endswith("/videos/new/"):
            limit = settings.VIDEO_MAX_MB + 2
        elif request.path == "/books/new/":
            limit = settings.BOOK_MAX_MB + 2
        elif "/assignments/" in request.path:
            limit = settings.WORK_MAX_MB + 2
        if size > limit * 1000000:
            return HttpResponse(
                "The upload is too large. The limit here is %d MB." % limit,
                status=413,
                content_type="text/plain",
            )
        response = self.get_response(request)
        response["Cache-Control"] = "private, no-store"
        # Not for search engines or web archives.
        response["X-Robots-Tag"] = "noindex, nofollow, noarchive, nosnippet"
        room = (
            ' "https://%s"' % settings.LIVE_SERVER
            if settings.LIVE_EMBED and "/live/" in request.path
            else ""
        )
        response["Permissions-Policy"] = (
            "camera=(self%s), microphone=(self%s), display-capture=(self%s), "
            "geolocation=()" % (room, room, room)
            if room
            else "camera=(), microphone=(), geolocation=()"
        )
        # The API serves this site only: other origins may not read or embed it.
        response["Cross-Origin-Resource-Policy"] = "same-origin"
        if not request.path.startswith("/admin/"):
            response["Content-Security-Policy"] = (
                "default-src 'self'; style-src 'self'; script-src 'self'; "
                "img-src 'self' data:; media-src 'self' blob:; object-src 'none'; "
                "base-uri 'none'; frame-ancestors 'none'; form-action 'self'"
                + ("; frame-src https://%s" % settings.LIVE_SERVER if room else "")
            )
        return response


class Compress:
    """Send pages and data compressed, which matters most on slow connections.
    Recordings and other files are left alone: they are compressed already and
    must stay seekable."""

    def __init__(self, get_response):
        from django.middleware.gzip import GZipMiddleware

        self.get_response = get_response
        self.gzip = GZipMiddleware(lambda request: None)

    def __call__(self, request):
        response = self.get_response(request)
        kind = response.get("Content-Type", "")
        if (
            kind.startswith(("text/", "application/json", "application/manifest"))
            and not response.streaming
            and response.status_code == 200
        ):
            return self.gzip.process_response(request, response)
        return response


class OneAddress:
    """Send the bare host name to the one published address."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if settings.SITE_ALIAS and request.get_host() == settings.SITE_ALIAS:
            return HttpResponsePermanentRedirect(
                "https://" + settings.SITE_HOST + request.get_full_path()
            )
        return self.get_response(request)


class FirstPassword:
    """Hold an account on the password page until its issued password is replaced."""

    open_paths = ("/password/", "/logout/", "/terms/", "/privacy/", "/account-deletion/", "/guide/", "/help/", "/manual/", "/offline/", "/sw.js", "/health/", "/static/")

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        u = request.user
        if (
            u.is_authenticated
            and u.must_change
            and not request.path.startswith(self.open_paths)
        ):
            if request.path.startswith(("/api/", "/speech/")):
                return JsonResponse(
                    {"error": "Choose a new password before you continue."}, status=403
                )
            return redirect("/password/")
        return self.get_response(request)


def inside(request):
    """Signed in, or holding a valid invitation link opened in this browser."""
    return request.user.is_authenticated or bool(request.session.get("invited"))


class Private:
    """Learn App is hidden from the general public. Its guide and manuals open
    only for people who are signed in or who have opened a valid invitation
    link. Everyone else is sent to the sign-in page. The privacy notice and the
    account deletion page open for anyone who has the address, because Google
    Play requires both; the sign-in page does not link to them."""

    hidden = ("/guide/", "/help/", "/manual/", "/install/")

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if request.path.startswith(self.hidden) and not inside(request):
            from django.contrib.auth.views import redirect_to_login

            return redirect_to_login(request.get_full_path(), "/login/")
        return self.get_response(request)


class Terms:
    """Nobody reads or posts anything until they accept the terms of use."""

    open_paths = (
        "/terms/", "/logout/", "/privacy/", "/account-deletion/", "/guide/",
        "/help/", "/manual/", "/offline/", "/sw.js", "/health/", "/static/",
        "/admin/", "/password/", "/invite/", "/.well-known/", "/robots.txt",
    )

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        u = request.user
        if (
            settings.TERMS_GATE
            and u.is_authenticated
            and not u.is_superuser
            and u.terms_version != settings.TERMS_VERSION
            and not request.path.startswith(self.open_paths)
        ):
            if request.path.startswith(("/api/", "/speech/")):
                return JsonResponse(
                    {"error": "Accept the terms of use before you continue."}, status=403
                )
            return redirect("/terms/")
        return self.get_response(request)


class Subscription:
    """Pause an institution whose subscription year has ended with automatic
    renewal switched off. Records are kept; public pages stay open."""

    open_paths = (
        "/logout/", "/terms/", "/privacy/", "/account-deletion/", "/guide/", "/help/", "/manual/", "/install/",
        "/offline/", "/sw.js", "/health/", "/static/", "/admin/",
    )

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        u = request.user
        if (
            u.is_authenticated
            and not u.is_superuser
            and u.institution_id
            and not request.path.startswith(self.open_paths)
            and not u.institution.current()
        ):
            text = (
                "The subscription for %s ended on %s. Your records are kept. "
                "Ask your institution to renew, or write to %s."
                % (
                    u.institution,
                    u.institution.subscription_ends.strftime("%-d %B %Y"),
                    settings.CONTACT["email"],
                )
            )
            if request.path.startswith(("/api/", "/speech/")):
                return JsonResponse({"error": text}, status=403)
            from django.shortcuts import render

            return render(request, "paused.html", {"text": text}, status=403)
        if (
            u.is_authenticated
            and u.role == "student"
            and not u.activated
            and not u.is_superuser
            and not request.path.startswith(self.open_paths)
        ):
            text = (
                "Your account has been created with registration number %s. It "
                "starts working when your lecturer or Head of Department "
                "activates it. Tell your lecturer that you have registered."
                % (u.student_id or "(none)")
            )
            if request.path.startswith(("/api/", "/speech/")):
                return JsonResponse({"error": text}, status=403)
            from django.shortcuts import render

            return render(request, "waiting.html", {"text": text}, status=403)
        return self.get_response(request)


def site(request):
    return {
        "DEMO": settings.DEMO,
        "CONTACT": settings.CONTACT,
        "LIVE_SERVER": settings.LIVE_SERVER,
        "ADDRESS": settings.SITE_HOST or request.get_host(),
        "RENEWALS": _renewals(request),
        "INSIDE": inside(request),
        "V": settings.VERSION,
        "MAIL": bool(settings.EMAIL_HOST),
        "ADMIN_EMAIL_SHOWN": settings.ADMIN_EMAIL,
    }


def _renewals(request):
    """On the administration front page: subscriptions ending within 90 days."""
    if request.path != "/admin/" or not getattr(request.user, "is_superuser", False):
        return []
    from classroom.models import Institution

    return list(Institution.ending_soon())
