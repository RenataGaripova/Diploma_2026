# Python modules
import hmac
from typing import Any

# Django + DRF modules
from django.conf import settings
from django.utils.translation import gettext_lazy as _
from drf_spectacular.utils import OpenApiResponse, extend_schema
from rest_framework.permissions import AllowAny
from rest_framework.request import Request as DRFRequest
from rest_framework.response import Response as DRFResponse
from rest_framework.status import HTTP_404_NOT_FOUND
from rest_framework.views import APIView

# Project modules
from apps.abstracts.helpers import error_response
from apps.reservations.services import process_due_reminders


class ReminderJobView(APIView):
    """
    Hourly job for an external scheduler (the free host has no cron).
    Protected by the X-Job-Token header; switched off without JOB_TOKEN.
    """

    permission_classes = (AllowAny,)
    authentication_classes = ()

    @extend_schema(
        summary="Send due reminders (scheduler only)",
        request=None,
        responses={200: OpenApiResponse(description='{"sent": n}'),
                   404: OpenApiResponse(description="Wrong or no token.")},
    )
    def post(self, request: DRFRequest, *args: Any, **kwargs: Any):
        """Runs the reminders job if the token matches."""
        token = request.headers.get("X-Job-Token", "")
        if not settings.JOB_TOKEN or not hmac.compare_digest(
            token.encode(), settings.JOB_TOKEN.encode()
        ):
            return error_response(_("Not found."), HTTP_404_NOT_FOUND)
        return DRFResponse({"sent": process_due_reminders()})
