# DRF modules
from rest_framework.routers import SimpleRouter

# Project modules
from apps.companies.views import PlatformCompanyViewSet, WarehouseViewSet

router_v1 = SimpleRouter()
router_v1.register(
    prefix="warehouses", viewset=WarehouseViewSet, basename="warehouses"
)
router_v1.register(
    prefix="platform/companies", viewset=PlatformCompanyViewSet,
    basename="platform-companies",
)

urlpatterns = router_v1.urls
