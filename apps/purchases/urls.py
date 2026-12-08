# DRF modules
from rest_framework.routers import SimpleRouter

# Project modules
from apps.purchases.views import PurchaseViewSet

router_v1 = SimpleRouter()
router_v1.register(
    prefix="purchase-requests", viewset=PurchaseViewSet,
    basename="purchase-requests",
)

urlpatterns = router_v1.urls
