from django.conf import settings
from django.http import HttpResponse, JsonResponse
from django.http import HttpResponsePermanentRedirect
from django.shortcuts import redirect


class Headers:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        request.get_host()
        if int(request.META.get("CONTENT_LENGTH") or 0) > 5500000:
            return HttpResponse("The upload exceeds the 5 MB limit.", status=413)
        response = self.get_response(request)
        response["Cache-Control"] = "private, no-store"
        response["Permissions-Policy"] = "camera=(), microphone=(), geolocation=()"
        # The API serves this site only: other origins may not read or embed it.
        response["Cross-Origin-Resource-Policy"] = "same-origin"
        if not request.path.startswith("/admin/"):
            response["Content-Security-Policy"] = (
                "default-src 'self'; style-src 'self'; script-src 'self'; "
                "img-src 'self' data:; object-src 'none'; base-uri 'none'; frame-ancestors 'none'; form-action 'self'"
            )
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

    open_paths = ("/password/", "/logout/", "/privacy/", "/health/", "/static/")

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


def site(request):
    return {"DEMO": settings.DEMO, "CONTACT": settings.CONTACT}
