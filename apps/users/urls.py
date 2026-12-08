# DRF modules
from rest_framework.routers import SimpleRouter

# Project modules
from apps.users.employees import EmployeeViewSet
from apps.users.views import AuthViewSet, InvitationViewSet

router_v1 = SimpleRouter()
router_v1.register(prefix="auth", viewset=AuthViewSet, basename="auth")
router_v1.register(
    prefix="invitations", viewset=InvitationViewSet, basename="invitations"
)
router_v1.register(
    prefix="employees", viewset=EmployeeViewSet, basename="employees"
)

urlpatterns = router_v1.urls
