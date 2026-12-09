# Python modules
from datetime import timedelta

from decouple import config


# ----------------------------------------------
# Env id
#
ENV_POSSIBLE_OPTIONS = (
    "local",
    "prod",
)
ENV_ID = config("SMARTSTOCK_ENV_ID", cast=str)


# ----------------------------------------------
# Secret key, common environmental variables
#
SECRET_KEY = config("SMARTSTOCK_SECRET_KEY", cast=str)
ADMIN_SITE_URL = config("SMARTSTOCK_ADMIN_SITE_URL", cast=str)
# Address of the Angular app for invitation links, e.g. https://smartstock.kz.
# Empty: links use the host of the request (frontend and API on one origin).
FRONTEND_URL = config("SMARTSTOCK_FRONTEND_URL", default="", cast=str)
# Secret for the hourly job endpoint POST /api/v1/jobs/reminders/
# (header X-Job-Token). Empty: the endpoint is switched off (404).
JOB_TOKEN = config("SMARTSTOCK_JOB_TOKEN", default="", cast=str)
# Optional AI for the assistant's chat (Google AI Studio). Empty: rules only.
GEMINI_API_KEY = config("SMARTSTOCK_GEMINI_API_KEY", default="", cast=str)
GEMINI_MODEL = config(
    "SMARTSTOCK_GEMINI_MODEL", default="gemini-2.5-flash-lite", cast=str
)
# Due reminders are also processed when employees open the app,
# at most once per this many seconds per company.
REMINDERS_ON_ACTIVITY_SECONDS = 300

# ----------------------------------------------
# Django Rest Framework Configuration
#
REST_FRAMEWORK = {
    "DEFAULT_PERMISSION_CLASSES": (
        "rest_framework.permissions.IsAuthenticated",
    ),
    "DEFAULT_AUTHENTICATION_CLASSES": (
        # JWT + blocks inactive users and users of deactivated companies
        "apps.users.authentication.ActiveUserJWTAuthentication",
    ),
    "DEFAULT_SCHEMA_CLASS": "drf_spectacular.openapi.AutoSchema",
    # used only by the public endpoints (apps/users/throttles.py)
    "DEFAULT_THROTTLE_RATES": {
        "login": "30/min",
        "login_phone": "5/min",
        "invitation": "20/min",
        "assistant": "20/min",
    },
    # How many proxies in front of Django add to X-Forwarded-For. 0: use
    # the socket address (local). Behind the hosting's proxy: 1, so the
    # client address is the one the proxy appended, not a header the
    # client typed.
    "NUM_PROXIES": config("SMARTSTOCK_NUM_PROXIES", default=0, cast=int),
}

# ----------------------------------------------
# DRF Spectacular config
#
SPECTACULAR_SETTINGS = {
    "TITLE": "SmartStock System API",
    "DESCRIPTION": (
        "API of SmartStock, a smart warehouse inventory system.\n\n"
        "**Authentication.** Send a short-lived JWT access token in the "
        "`Authorization: Bearer <token>` header. The refresh token is never "
        "returned in a response body: it is kept in an HttpOnly cookie that is "
        "only sent to the authentication endpoints.\n\n"
        "**Language.** Messages are returned in the language from the "
        "`Accept-Language` header: `en` (default), `ru` or `kk`."
    ),
    "VERSION": "1.0.0",
    "SERVE_INCLUDE_SCHEMA": False,
    "COMPONENT_SPLIT_REQUEST": True,
    "SCHEMA_PATH_PREFIX": r"/api/(v[0-9]+/)?",
    "SWAGGER_UI_SETTINGS": {
        "deepLinking": True,
        "displayRequestDuration": True,
        "filter": True,
    },
    "ENUM_NAME_OVERRIDES": {
        "InvitationStatusEnum": "apps.abstracts.choices.InvitationStatus",
        "ReservationStatusEnum": "apps.abstracts.choices.ReservationStatus",
        "UserRoleEnum": "apps.users.models.CustomUser.Role",
        "CompanyRoleEnum": "apps.users.employees.COMPANY_ROLES",
    },
}

# ----------------------------------------------
# Simple JWT Configuration
#
SIMPLE_JWT = {
    "ALGORITHM": "HS256",
    "SIGNING_KEY": SECRET_KEY,
    "AUTH_HEADER_TYPES": ("Bearer",),
    "AUTH_HEADER_NAME": "HTTP_AUTHORIZATION",
    "LEEWAY": 60,  # seconds
    "ACCESS_TOKEN_LIFETIME": timedelta(minutes=15),
    "REFRESH_TOKEN_LIFETIME": timedelta(days=14),
    "ROTATE_REFRESH_TOKENS": True,
    "BLACKLIST_AFTER_ROTATION": True,
    "UPDATE_LAST_LOGIN": True,
    "USER_ID_FIELD": "id",
    "USER_ID_CLAIM": "user_id",
    "USER_AUTHENTICATION_RULE": "apps.users.authentication.is_user_allowed",
    "CHECK_REVOKE_TOKEN": True,
    "AUTH_TOKEN_CLASSES": ("rest_framework_simplejwt.tokens.AccessToken",),
    "TOKEN_TYPE_CLAIM": "token_type",
    "TOKEN_USER_CLASS": "rest_framework_simplejwt.models.TokenUser",
    "JTI_CLAIM": "jti",
    "TOKEN_OBTAIN_SERIALIZER": "rest_framework_simplejwt.serializers.TokenObtainPairSerializer",
    "TOKEN_REFRESH_SERIALIZER": "rest_framework_simplejwt.serializers.TokenRefreshSerializer",
    "TOKEN_VERIFY_SERIALIZER": "rest_framework_simplejwt.serializers.TokenVerifySerializer",
    "TOKEN_BLACKLIST_SERIALIZER": "rest_framework_simplejwt.serializers.TokenBlacklistSerializer",
}

# ----------------------------------------------
# Refresh token cookie
#
# Refresh token lives in an HttpOnly cookie (JavaScript can not read it),
# access token is kept only in frontend memory.
REFRESH_COOKIE_NAME = "refresh_token"
# Browser sends the cookie only to the authentication endpoints
REFRESH_COOKIE_PATH = "/api/v1/auth/"
REFRESH_COOKIE_SAMESITE = "Strict"
REFRESH_COOKIE_SECURE = True
