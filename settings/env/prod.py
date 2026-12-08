# Python modules
import os
from urllib.parse import parse_qs, unquote, urlparse

from decouple import Csv, config

# Project modules
from settings.base import *  # noqa: F403


# Configure local variables
DEBUG = False
ALLOWED_HOSTS = config("SMARTSTOCK_ALLOWED_HOSTS", default="", cast=Csv())
CSRF_TRUSTED_ORIGINS = config(
    "SMARTSTOCK_CSRF_TRUSTED_ORIGINS", default="", cast=Csv()
)
# Render gives the public host name of the service: allow it automatically
RENDER_HOST = os.environ.get("RENDER_EXTERNAL_HOSTNAME", "")
if RENDER_HOST:
    ALLOWED_HOSTS = [*ALLOWED_HOSTS, RENDER_HOST]
    CSRF_TRUSTED_ORIGINS = [*CSRF_TRUSTED_ORIGINS, f"https://{RENDER_HOST}"]

# ----------------------------------------------
# Security
#
# Django runs behind a reverse proxy (nginx or the hosting's router) that
# terminates HTTPS and sets the X-Forwarded-Proto header.
SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
SECURE_SSL_REDIRECT = config("SMARTSTOCK_SECURE_SSL_REDIRECT", default=True, cast=bool)
SESSION_COOKIE_SECURE = True
CSRF_COOKIE_SECURE = True
SECURE_CONTENT_TYPE_NOSNIFF = True
SECURE_REFERRER_POLICY = "same-origin"
X_FRAME_OPTIONS = "DENY"
# Browsers remember HSTS, so enable it only once HTTPS works reliably.
SECURE_HSTS_SECONDS = config("SMARTSTOCK_SECURE_HSTS_SECONDS", default=0, cast=int)
SECURE_HSTS_INCLUDE_SUBDOMAINS = False
SECURE_HSTS_PRELOAD = False

# ----------------------------------------------
# Static files and the Angular app on the same origin as the API
#
# WhiteNoise serves Django's static files and the built Angular files;
# settings/urls.py returns index.html for the app's own routes.
MIDDLEWARE.insert(  # noqa: F405
    MIDDLEWARE.index("django.middleware.security.SecurityMiddleware") + 1,  # noqa: F405
    "whitenoise.middleware.WhiteNoiseMiddleware",
)
STORAGES = {
    "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
    "staticfiles": {
        "BACKEND": "whitenoise.storage.CompressedManifestStaticFilesStorage"
    },
}
WHITENOISE_ROOT = FRONTEND_DIST  # noqa: F405

# ----------------------------------------------
# Database configuration
#
# Either one URL (Neon, Render, Railway give it as is), e.g.
# postgresql://user:password@host/db?sslmode=require, or separate variables.
DATABASE_URL = config("SMARTSTOCK_DATABASE_URL", default="")


def database_from_url(url: str) -> dict:
    """Django DATABASES entry from a postgresql:// URL."""
    parsed = urlparse(url)
    options = {
        key: values[-1] for key, values in parse_qs(parsed.query).items()
    }
    return {
        "ENGINE": "django.db.backends.postgresql",
        "NAME": unquote(parsed.path.lstrip("/")),
        "USER": unquote(parsed.username or ""),
        "PASSWORD": unquote(parsed.password or ""),
        "HOST": parsed.hostname or "",
        "PORT": str(parsed.port or 5432),
        "OPTIONS": options,
        "CONN_MAX_AGE": 60,
        "CONN_HEALTH_CHECKS": True,
    }


if DATABASE_URL:
    DATABASES = {"default": database_from_url(DATABASE_URL)}
else:
    DATABASES = {
        "default": {
            "ENGINE": "django.db.backends.postgresql",
            "NAME": config("SMARTSTOCK_DB_NAME", cast=str),
            "USER": config("SMARTSTOCK_DB_USER", cast=str),
            "PASSWORD": config("SMARTSTOCK_DB_PASSWORD", cast=str),
            "HOST": config("SMARTSTOCK_DB_HOST", cast=str),
            "PORT": config("SMARTSTOCK_DB_PORT", cast=str),
            "CONN_MAX_AGE": 60,
            "CONN_HEALTH_CHECKS": True,
        }
    }

# ----------------------------------------------
# Logging: errors to the console, the hosting collects it
#
LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "handlers": {"console": {"class": "logging.StreamHandler"}},
    "root": {"handlers": ["console"], "level": "WARNING"},
}
