# DRF modules
from rest_framework.routers import SimpleRouter

# Project modules
from apps.reservations.views import ReservationViewSet

router_v1 = SimpleRouter()
router_v1.register(
    prefix="reservations", viewset=ReservationViewSet, basename="reservations"
)

urlpatterns = router_v1.urls
