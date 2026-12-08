# Django modules
from django.conf import settings
from django.contrib import admin
from django.http import FileResponse, Http404, HttpRequest
from django.urls import include, path, re_path
from django.views.decorators.cache import never_cache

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


@never_cache
def angular_app(request: HttpRequest, *args, **kwargs) -> FileResponse:
    """
    index.html of the Angular app for its own routes (/catalog, /invite/...),
    so the app and the API share one origin and the SameSite=Strict refresh
    cookie works. Files of the app are served by WhiteNoise.
    """
    index = settings.FRONTEND_DIST / "index.html"
    if not index.exists():
        raise Http404("The frontend is not built.")
    return FileResponse(index.open("rb"), content_type="text/html")


# everything that is not the API, the admin or a static file
urlpatterns.append(
    re_path(r"^(?!api/|static/|" + ADMIN_SITE_URL.strip("/") + r"/).*$",
            angular_app, name="angular-app")
)
