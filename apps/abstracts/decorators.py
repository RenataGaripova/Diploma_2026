# Python modules
from functools import wraps
from typing import Any, Callable, Optional, Type, Union

# Django modules
from django.db.models import Manager, QuerySet

# DRF modules
from rest_framework.request import Request as DRFRequest
from rest_framework.response import Response as DRFResponse
from rest_framework.serializers import Serializer
from rest_framework.status import HTTP_400_BAD_REQUEST, HTTP_404_NOT_FOUND

# Project modules
from apps.abstracts.helpers import error_response

# Static queryset / manager, or a function that builds it from the request
# (needed to limit objects to the user's company)
QuerySource = Union[QuerySet, Manager, Callable[[DRFRequest], QuerySet]]


def validate_serializer_data(
    serializer_class: Type[Serializer],
    context: Optional[dict[str, Any]] = None,
    many: bool = False,
) -> Callable:
    """
    Validates request data with the serializer before the view runs.
    """

    def decorator(
        func: Callable[..., DRFResponse],
    ) -> Callable[..., DRFResponse]:
        @wraps(func)
        def wrapper(
            self: Any, request: DRFRequest, *args: Any, **kwargs: Any
        ) -> DRFResponse:
            # new dict for every request: the decorator's dict is shared
            local_context: dict[str, Any] = {
                **(context or {}),
                "request": request,
                "view": self,
            }
            if "object" in kwargs:
                local_context["object"] = kwargs["object"]

            is_update = request.method in ("PUT", "PATCH")
            has_body = request.method in ("POST", "PUT", "PATCH")
            serializer: Serializer = serializer_class(
                instance=kwargs.get("object") if is_update else None,
                data=request.data if has_body else request.query_params,
                context=local_context,
                many=many,
                partial=request.method == "PATCH",
            )
            if not serializer.is_valid():
                return DRFResponse(
                    data=serializer.errors, status=HTTP_400_BAD_REQUEST
                )

            kwargs["validated_data"] = serializer.validated_data
            kwargs["serializer"] = serializer
            return func(self, request, *args, **kwargs)

        return wrapper

    return decorator


def find_object(
    source: QuerySource,
    not_found_message: str,
    lookup_kwarg: str = "pk",
) -> Callable:
    """
    Finds the object by the id from the URL and passes it as kwargs["object"].

    A non-numeric id, an object of another company and a missing object
    all give the same 404.
    """

    def decorator(
        func: Callable[..., DRFResponse],
    ) -> Callable[..., DRFResponse]:
        @wraps(func)
        def wrapper(
            self: Any, request: DRFRequest, *args: Any, **kwargs: Any
        ) -> DRFResponse:
            pk = str(kwargs.get(lookup_kwarg, ""))
            # isascii: "²".isdigit() is True, but int("²") fails
            if not (pk.isascii() and pk.isdigit()):
                return error_response(not_found_message, HTTP_404_NOT_FOUND)

            queryset: QuerySet = (
                source(request) if callable(source) else source.all()
            )
            try:
                found = queryset.get(pk=int(pk))
            except queryset.model.DoesNotExist:
                return error_response(not_found_message, HTTP_404_NOT_FOUND)

            # the view runs outside try: its own DoesNotExist is not a 404
            kwargs["object"] = found
            return func(self, request, *args, **kwargs)

        return wrapper

    return decorator
