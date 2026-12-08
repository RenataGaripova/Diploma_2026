# DRF modules
from rest_framework.routers import SimpleRouter

# Project modules
from apps.assistant.views import AssistantViewSet

router_v1 = SimpleRouter()
router_v1.register(prefix="assistant", viewset=AssistantViewSet,
                   basename="assistant")

urlpatterns = router_v1.urls
