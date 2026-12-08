# Django + DRF modules
from django.urls import path
from rest_framework.routers import SimpleRouter

# Project modules
from apps.inventory.dashboard import DashboardView
from apps.inventory.views import MovementViewSet, StockViewSet

router_v1 = SimpleRouter()
router_v1.register(prefix="stock", viewset=StockViewSet, basename="stock")
router_v1.register(
    prefix="movements", viewset=MovementViewSet, basename="movements"
)

urlpatterns = router_v1.urls + [
    path("dashboard/", DashboardView.as_view(), name="dashboard"),
]
