# Python modules
from typing import Any

# Django + DRF modules
from django.core.exceptions import NON_FIELD_ERRORS
from django.core.exceptions import ValidationError as DjangoValidationError
from rest_framework.response import Response as DRFResponse
from rest_framework.settings import api_settings as drf_settings


def error_response(message: str, status: int) -> DRFResponse:
    """Response with one error message, same shape as DRF errors: {"detail": ...}."""
    return DRFResponse({"detail": message}, status=status)


def to_drf_errors(error: DjangoValidationError) -> dict[str, Any]:
    """Converts model full_clean() errors to the DRF error format."""
    return {
        drf_settings.NON_FIELD_ERRORS_KEY
        if key == NON_FIELD_ERRORS
        else key: value
        for key, value in error.message_dict.items()
    }
