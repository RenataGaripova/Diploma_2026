# Python modules
import sys

from decouple import config

# Project modules
from settings.base import *  # noqa: F403

# Configure local settings
DEBUG = True
INTERNAL_IPS = [
    "127.0.0.1",
]
ALLOWED_HOSTS = ["*"]
FRONTEND_URL = "http://localhost:4200"

REFRESH_COOKIE_SECURE = False

# ----------------------------------------------
# Database configuration
#
# SQLite by default. With SMARTSTOCK_DB_HOST set (scripts/dev-db.sh starts a
# project-only PostgreSQL) the same database engine as in prod is used:
# row locking and the cross-company foreign keys work only on PostgreSQL.
if config("SMARTSTOCK_DB_HOST", default=""):
    DATABASES = {
        "default": {
            "ENGINE": "django.db.backends.postgresql",
            "NAME": config("SMARTSTOCK_DB_NAME", cast=str),
            "USER": config("SMARTSTOCK_DB_USER", cast=str),
            "PASSWORD": config("SMARTSTOCK_DB_PASSWORD", default=""),
            "HOST": config("SMARTSTOCK_DB_HOST", cast=str),
            "PORT": config("SMARTSTOCK_DB_PORT", cast=str),
        }
    }
else:
    DATABASES = {
        "default": {
            "ENGINE": "django.db.backends.sqlite3",
            "NAME": BASE_DIR / "db.sqlite3",  # noqa: F405
        }
    }

# Tests create many users: a fast hasher keeps the suite quick.
# Never used outside `manage.py test`.
if len(sys.argv) > 1 and sys.argv[1] == "test":
    PASSWORD_HASHERS = ["django.contrib.auth.hashers.MD5PasswordHasher"]
