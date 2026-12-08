# Python modules
from typing import Any

# Django + DRF modules
from django.db.models import QuerySet
from django.utils.translation import gettext_lazy as _
from drf_spectacular.utils import (
    OpenApiParameter,
    OpenApiResponse,
    extend_schema,
)
from rest_framework.decorators import action
from rest_framework.request import Request as DRFRequest
from rest_framework.response import Response as DRFResponse
from rest_framework.viewsets import ViewSet

# Project modules
from apps.abstracts.decorators import find_object, validate_serializer_data
from apps.abstracts.serializers import page_serializer
from apps.abstracts.views import paginated
from apps.notifications.models import Notification
from apps.notifications.serializers import (
    NotificationListQuerySerializer,
    NotificationSerializer,
    UnreadCountSerializer,
)
from apps.reservations.services import process_reminders_on_activity
from apps.users.permissions import IsCompanyEmployee


def own_notifications(request: DRFRequest) -> QuerySet[Notification]:
    """Notifications addressed to the current user only."""
    return Notification.objects.filter(user=request.user)


class NotificationViewSet(ViewSet):
    """The current user's notifications."""

    NOT_FOUND_MSG = _("Notification not found.")

    permission_classes = (IsCompanyEmployee,)
    lookup_value_regex = r"\d+"
    queryset = Notification.objects.none()

    @extend_schema(
        summary="My notifications",
        parameters=[
            NotificationListQuerySerializer,
            OpenApiParameter(name="page", type=int, required=False),
        ],
        responses={200: page_serializer(
            "NotificationPageSerializer", NotificationSerializer
        )},
    )
    @validate_serializer_data(NotificationListQuerySerializer)
    def list(
        self, request: DRFRequest, validated_data: dict[str, Any], **kwargs
    ) -> DRFResponse:
        """Newest first; due reminders of the company are sent first."""
        process_reminders_on_activity(request.user.company_id)
        notifications = own_notifications(request)
        if validated_data["unread"]:
            notifications = notifications.filter(is_read=False)
        return paginated(
            request, self, notifications.order_by("-created_at", "-pk"),
            NotificationSerializer,
        )

    @extend_schema(summary="Number of unread notifications",
                   responses=UnreadCountSerializer)
    @action(detail=False, methods=["get"], url_path="unread-count")
    def unread_count(self, request: DRFRequest) -> DRFResponse:
        """Polled by the interface; also sends due reminders."""
        process_reminders_on_activity(request.user.company_id)
        return DRFResponse({
            "count": own_notifications(request).filter(is_read=False).count()
        })

    @extend_schema(summary="Mark as read", request=None,
                   responses={200: NotificationSerializer,
                              404: OpenApiResponse()})
    @action(detail=True, methods=["post"])
    @find_object(own_notifications, NOT_FOUND_MSG)
    def read(
        self, request: DRFRequest, object: Notification, **kwargs
    ) -> DRFResponse:
        """Marks one notification as read."""
        if not object.is_read:
            object.is_read = True
            object.save(update_fields=("is_read", "updated_at"))
        return DRFResponse(NotificationSerializer(object).data)

    @extend_schema(summary="Mark all as read", request=None,
                   responses=UnreadCountSerializer)
    @action(detail=False, methods=["post"], url_path="read-all")
    def read_all(self, request: DRFRequest) -> DRFResponse:
        """Marks every notification of the user as read."""
        own_notifications(request).filter(is_read=False).update(
            is_read=True
        )
        return DRFResponse({"count": 0})
