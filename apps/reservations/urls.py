# Django + DRF modules
from django.urls import path
from rest_framework.routers import SimpleRouter

# Project modules
from apps.reservations.jobs import ReminderJobView
from apps.reservations.views import ReservationViewSet

router_v1 = SimpleRouter()
router_v1.register(
    prefix="reservations", viewset=ReservationViewSet, basename="reservations"
)

urlpatterns = router_v1.urls + [
    path("jobs/reminders/", ReminderJobView.as_view(), name="job-reminders"),
]
