import os
import tempfile
from datetime import timedelta
from pathlib import Path

import dj_database_url
from django.core.exceptions import ImproperlyConfigured

BASE_DIR = Path(__file__).resolve().parent.parent
# On a private server the settings live in a .env file beside manage.py.
if (BASE_DIR / ".env").is_file():
    for line in (BASE_DIR / ".env").read_text(encoding="utf-8").splitlines():
        key, sep, value = line.strip().partition("=")
        if sep and key and not key.startswith("#"):
            os.environ.setdefault(key.strip(), value.strip().strip("'\""))
LIVE = os.getenv("APP_ENV") == "production"
DEBUG = not LIVE and os.getenv("DEBUG") == "1"
# Demonstration mode: fictional sample classes only, one private sandbox per
# visitor, no passwords and no administration. Never combine with real records.
DEMO = os.getenv("DEMO_MODE") == "1"
SECRET_KEY = os.getenv("DJANGO_SECRET_KEY", "")
URL = os.getenv("DATABASE_URL", "")
if LIVE and len(SECRET_KEY) < 50:
    raise ImproperlyConfigured(
        "Set a random DJANGO_SECRET_KEY (50+ characters) before publishing."
    )
POSTGRES = URL.startswith(("postgres://", "postgresql://"))
# A named SQLite file is accepted on a private server with a persistent disk.
SQLITE_FILE = URL.startswith("sqlite:///")
if LIVE and not DEMO and not (POSTGRES or SQLITE_FILE):
    raise ImproperlyConfigured(
        "Set DATABASE_URL to PostgreSQL, or to a sqlite:/// file on a private "
        "server, before publishing a service that holds real records."
    )
if not SECRET_KEY:
    SECRET_KEY = "django-insecure-local-only-not-for-publishing"
DATABASES = {
    "default": (
        dj_database_url.parse(URL, conn_max_age=30, conn_health_checks=True)
        if URL
        else {
            "ENGINE": "django.db.backends.sqlite3",
            "NAME": BASE_DIR / ("demo.sqlite3" if DEMO else "local.sqlite3"),
            "OPTIONS": {
                "timeout": 20,
                "transaction_mode": "IMMEDIATE",
                "init_command": "PRAGMA journal_mode=WAL;",
            },
        }
    )
}
if POSTGRES:
    # Readings and messages need Unicode whatever the server's default is.
    DATABASES["default"]["TEST"] = {"CHARSET": "UTF8", "TEMPLATE": "template0"}
elif URL.startswith("sqlite:///"):
    _file = Path(DATABASES["default"]["NAME"])
    if not _file.is_absolute():
        _file = BASE_DIR / _file
    _file.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    DATABASES["default"].update(
        NAME=_file,
        CONN_MAX_AGE=0,
        OPTIONS={
            "timeout": 20,
            "transaction_mode": "IMMEDIATE",
            "init_command": "PRAGMA journal_mode=WAL;",
        },
    )
# The published service answers at one address only. Any other host name is
# refused, and the bare name only redirects to the full address.
SITE_HOST = os.getenv("SITE_HOST", "www.learn.newsoftplc.net")
# The same name with or without "www." only redirects to the address above.
SITE_ALIAS = SITE_HOST[4:] if SITE_HOST.startswith("www.") else "www." + SITE_HOST
if LIVE and SITE_HOST:
    ALLOWED_HOSTS = [SITE_HOST] + ([SITE_ALIAS] if SITE_ALIAS else [])
    CSRF_TRUSTED_ORIGINS = ["https://" + SITE_HOST]
else:
    SITE_HOST = SITE_ALIAS = ""
    ALLOWED_HOSTS = [
        h.strip()
        for h in os.getenv("APP_HOSTS", "").split(",")
        if h.strip() and "*" not in h
    ]
if not LIVE:
    ALLOWED_HOSTS += ["127.0.0.1", "localhost", "testserver"]
if LIVE:
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
SECURE_SSL_REDIRECT = LIVE
# The hosting health check calls these two paths without HTTPS headers.
SECURE_REDIRECT_EXEMPT = [r"^health/$", r"^$"]
SECURE_HSTS_SECONDS = 2592000 if LIVE else 0
SESSION_COOKIE_SECURE = CSRF_COOKIE_SECURE = LIVE
SESSION_COOKIE_HTTPONLY = CSRF_COOKIE_HTTPONLY = True
SESSION_COOKIE_AGE = 60 * 60 * 12
SESSION_EXPIRE_AT_BROWSER_CLOSE = True
SECURE_REFERRER_POLICY = "same-origin"
DATA_UPLOAD_MAX_MEMORY_SIZE = 1500000
FILE_UPLOAD_MAX_MEMORY_SIZE = 0
DATA_UPLOAD_MAX_NUMBER_FILES = 2  # a recording with its captions file
INSTALLED_APPS = [
    "django.contrib." + s
    for s in ("admin", "auth", "contenttypes", "sessions", "messages", "staticfiles")
] + ["axes", "classroom"]
MIDDLEWARE = [
    "portal.middleware.OneAddress",
    "django.middleware.security.SecurityMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "portal.middleware.Compress",
    "portal.middleware.Headers",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "portal.middleware.Private",
    "portal.middleware.FirstPassword",
    "portal.middleware.Terms",
    "portal.middleware.Subscription",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
    "axes.middleware.AxesMiddleware",
]
AUTH_USER_MODEL = "classroom.Person"
AUTHENTICATION_BACKENDS = [
    "axes.backends.AxesStandaloneBackend",
    "classroom.campus.EmailSignIn",
    "django.contrib.auth.backends.ModelBackend",
]
AXES_LOCKOUT_PARAMETERS = ["username"]
AXES_COOLOFF_TIME = timedelta(minutes=15)
AXES_FAILURE_LIMIT = 7
AXES_RESET_ON_SUCCESS = True
AXES_ENABLE_ACCESS_FAILURE_LOG = False
AXES_LOCKOUT_TEMPLATE = "locked.html"
PASSWORD_HASHERS = [
    "django.contrib.auth.hashers.Argon2PasswordHasher",
    "django.contrib.auth.hashers.PBKDF2PasswordHasher",
]
AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation." + s}
    for s in (
        "UserAttributeSimilarityValidator",
        "CommonPasswordValidator",
        "NumericPasswordValidator",
    )
] + [
    {
        "NAME": "django.contrib.auth.password_validation.MinimumLengthValidator",
        "OPTIONS": {"min_length": 12},
    }
]
ROOT_URLCONF = "portal.urls"
TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [BASE_DIR / "templates"],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
                "portal.middleware.site",
            ]
        },
    }
]
WSGI_APPLICATION = "portal.wsgi.application"
LOGIN_URL = "/login/"
LOGIN_REDIRECT_URL = "/"
LOGOUT_REDIRECT_URL = "/login/"
TIME_ZONE = "Africa/Lagos"
LANGUAGE_CODE = "en-gb"
USE_I18N = USE_TZ = True
STATIC_URL = "/static/"
STATIC_ROOT = BASE_DIR / "public"
STATICFILES_DIRS = [BASE_DIR / "static"]
WHITENOISE_USE_FINDERS = not LIVE
# For slow connections: styles and scripts are stored compressed and kept by
# the browser for 30 days. Their addresses carry the release number, so a new
# release is fetched at once.
STORAGES = {
    "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
    "staticfiles": {"BACKEND": "whitenoise.storage.CompressedStaticFilesStorage"},
}
WHITENOISE_MAX_AGE = 60 * 60 * 24 * 30 if LIVE else 0
VERSION = "2.8.0"
# A password-reset link sent by email works for two hours, once.
PASSWORD_RESET_TIMEOUT = 2 * 60 * 60
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"
CSRF_FAILURE_VIEW = "classroom.views.csrf_failure"
# Per-process counters are enough for one pilot VM. Use a shared cache such as
# Redis before running more than one server.
CACHES = {
    "default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache"},
    "audio": {
        "BACKEND": "django.core.cache.backends.filebased.FileBasedCache",
        "LOCATION": os.path.join(tempfile.gettempdir(), "newsoft-learn-audio"),
        "TIMEOUT": 60 * 60 * 24 * 7,
        "OPTIONS": {"MAX_ENTRIES": 3000},
    },
}
CONTACT = {
    "email": os.getenv("SUPPORT_EMAIL", "enquiry@new-soft-group.net"),
}
# Invitations are emailed when a mail server is configured. Without one, the
# person who invites copies the private link and sends it.
EMAIL_HOST = os.getenv("EMAIL_HOST", "")
EMAIL_PORT = int(os.getenv("EMAIL_PORT", "587"))
EMAIL_HOST_USER = os.getenv("EMAIL_HOST_USER", "")
EMAIL_HOST_PASSWORD = os.getenv("EMAIL_HOST_PASSWORD", "")
EMAIL_USE_TLS = os.getenv("EMAIL_USE_TLS", "1") == "1"
EMAIL_TIMEOUT = 15
DEFAULT_FROM_EMAIL = os.getenv("EMAIL_FROM", "Learn App <enquiry@new-soft-group.net>")
SILENCED_SYSTEM_CHECKS = ["axes.W006"]  # usernames are locked, not shared campus IPs

APP_NAME = "Learn App"
# Everyone accepts the terms of use before using the platform. Change the
# version when the terms change, and everyone is asked again.
TERMS_VERSION = "2026-12-31"
TERMS_GATE = not DEMO
TEST_RUNNER = "classroom.runner.Runner"
# The Android app. Google Play signs the app with its own key: put that key's
# SHA-256 fingerprint here (Play Console, app signing page). Several are
# separated by commas, for example the Play key and the upload key.
ANDROID_PACKAGE = os.getenv("ANDROID_PACKAGE", "net.newsoftplc.learnapp")
ANDROID_CERT_SHA256 = [
    f.strip().upper()
    for f in os.getenv("ANDROID_CERT_SHA256", "").split(",")
    if f.strip()
]
# The first administrator. The first-administrator invitation is tied to it.
ADMIN_EMAIL = os.getenv("ADMIN_EMAIL", "info.ntt@proton.me")
# Uploaded recordings and student work. Never served by the web server
# directly: every request passes the access checks in classroom/campus.py.
MEDIA_ROOT = BASE_DIR / "data" / "media"
VIDEO_MAX_MB = int(os.getenv("VIDEO_MAX_MB", "300"))
WORK_MAX_MB = int(os.getenv("WORK_MAX_MB", "20"))
BOOK_MAX_MB = int(os.getenv("BOOK_MAX_MB", "60"))
# Live classes open in a Jitsi-compatible meeting server. kMeet is free, needs
# no account and is hosted in Switzerland. Use your own Jitsi server by name.
LIVE_SERVER = os.getenv("LIVE_SERVER", "kmeet.infomaniak.com")
# 1 shows the room inside the app. Only for a server that permits framing,
# such as your own Jitsi server.
LIVE_EMBED = os.getenv("LIVE_EMBED", "0") == "1"
MESSAGE_STORAGE = "django.contrib.messages.storage.session.SessionStorage"
