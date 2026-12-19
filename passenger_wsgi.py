"""Entry point for hosts that run Python through Passenger, such as cPanel."""

import os

os.environ.setdefault("APP_ENV", "production")
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "portal.settings")

from portal.wsgi import application as _django  # noqa: E402


def application(environ, start_response):
    # Passenger reports HTTPS in the request itself, not in a proxy header.
    if environ.get("HTTPS") == "on" or environ.get("wsgi.url_scheme") == "https":
        environ["HTTP_X_FORWARDED_PROTO"] = "https"
    return _django(environ, start_response)
