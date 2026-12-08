# Python modules
from typing import Any, Callable

# Django + DRF modules
from django.core.exceptions import ValidationError as DjangoValidationError
from django.db.models import QuerySet
from rest_framework.exceptions import NotFound
from rest_framework.request import Request as DRFRequest
from rest_framework.response import Response as DRFResponse
from rest_framework.serializers import Serializer
from rest_framework.status import HTTP_400_BAD_REQUEST, HTTP_404_NOT_FOUND

# Project modules
from apps.abstracts.helpers import (
    BusinessRuleError,
    error_response,
    to_drf_errors,
)
from apps.abstracts.pagination import DefaultPagination


def run_service(
    operation: Callable[[], Any],
    respond: Callable[[Any], DRFResponse],
) -> DRFResponse:
    """
    Runs a business operation and turns its errors into API responses:
    BusinessRuleError -> {"detail": ...} with its status,
    model ValidationError -> 400 by field.
    """
    try:
        result = operation()
    except BusinessRuleError as error:
        return error_response(error.message, error.status)
    except DjangoValidationError as error:
        if hasattr(error, "error_dict"):
            return DRFResponse(
                to_drf_errors(error), status=HTTP_400_BAD_REQUEST
            )
        return error_response(" ".join(error.messages), HTTP_400_BAD_REQUEST)
    return respond(result)


def paginated(
    request: DRFRequest,
    view: Any,
    queryset: QuerySet,
    serializer_class: type[Serializer],
    context: dict[str, Any] | None = None,
) -> DRFResponse:
    """One page of the queryset; a page that does not exist gives 404."""
    paginator = DefaultPagination()
    try:
        page = paginator.paginate_queryset(queryset, request, view=view)
    except NotFound as error:
        return error_response(error.detail, HTTP_404_NOT_FOUND)
    return paginator.get_paginated_response(
        serializer_class(
            page, many=True, context={"request": request, **(context or {})}
        ).data
    )
