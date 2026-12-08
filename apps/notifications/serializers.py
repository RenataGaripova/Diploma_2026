# DRF modules
from rest_framework.serializers import (
    BooleanField,
    IntegerField,
    ModelSerializer,
    Serializer,
)

# Project modules
from apps.notifications.models import Notification


class NotificationSerializer(ModelSerializer):
    """In-app notification of the current user."""

    class Meta:
        model = Notification
        fields = (
            "id",
            "type",
            "message",
            "is_read",
            "reservation",
            "purchase_request",
            "created_at",
        )
        read_only_fields = fields


class NotificationListQuerySerializer(Serializer):
    """?unread=true shows only unread notifications."""

    unread = BooleanField(required=False, default=False)


class UnreadCountSerializer(Serializer):
    """Number of unread notifications."""

    count = IntegerField(read_only=True)
