# Django modules
from django.contrib import admin
from django.urls import path, include

# Third party modules
from drf_spectacular.views import (
    SpectacularAPIView,
    SpectacularRedocView,
    SpectacularSwaggerView,
)

# Project modules
from settings.conf import ADMIN_SITE_URL

urlpatterns = [
    path(ADMIN_SITE_URL, admin.site.urls),
    path("api/v1/", include("apps.users.urls")),
    path("api/v1/", include("apps.products.urls")),
    path("api/v1/", include("apps.reservations.urls")),
    path("api/v1/", include("apps.notifications.urls")),
    path("api/v1/", include("apps.inventory.urls")),
    path("api/v1/", include("apps.purchases.urls")),
    path("api/v1/", include("apps.companies.urls")),
    path("api/v1/", include("apps.history.urls")),
    path("api/v1/", include("apps.assistant.urls")),
    path("api/v1/schema/", SpectacularAPIView.as_view(), name="schema"),
    path(
        "api/v1/docs/swagger/",
        SpectacularSwaggerView.as_view(url_name="schema"),
        name="swagger-ui",
    ),
    path(
        "api/v1/docs/redoc/",
        SpectacularRedocView.as_view(url_name="schema"),
        name="redoc",
    ),
]
