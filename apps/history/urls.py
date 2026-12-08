# DRF modules
from rest_framework.routers import SimpleRouter

# Project modules
from apps.history.views import HistoryViewSet

router_v1 = SimpleRouter()
router_v1.register(prefix="history", viewset=HistoryViewSet, basename="history")

urlpatterns = router_v1.urls
