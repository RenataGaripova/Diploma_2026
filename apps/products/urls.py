# DRF modules
from rest_framework.routers import SimpleRouter

# Project modules
from apps.products.views import ProductViewSet

router_v1 = SimpleRouter()
router_v1.register(
    prefix="products", viewset=ProductViewSet, basename="products"
)

urlpatterns = router_v1.urls
