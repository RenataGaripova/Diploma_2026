# DRF modules
from rest_framework.routers import SimpleRouter

# Project modules
from apps.notifications.views import NotificationViewSet

router_v1 = SimpleRouter()
router_v1.register(
    prefix="notifications",
    viewset=NotificationViewSet,
    basename="notifications",
)

urlpatterns = router_v1.urls
