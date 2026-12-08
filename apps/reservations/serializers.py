# Python modules
from decimal import Decimal
from typing import Any

# Django + DRF modules
from django.db.models import QuerySet
from django.utils.translation import gettext_lazy as _
from rest_framework.serializers import (
    BooleanField,
    CharField,
    ChoiceField,
    DecimalField,
    ListField,
    ModelSerializer,
    PrimaryKeyRelatedField,
    Serializer,
    SerializerMethodField,
)

# Project modules
from apps.abstracts.choices import DeliveryStatus, ReservationStatus
from apps.abstracts.models import QUANTITY_DECIMAL_PLACES, QUANTITY_MAX_DIGITS
from apps.abstracts.serializers import (
    ProductBriefSerializer,
    WarehouseBriefSerializer,
)
from apps.companies.models import Warehouse
from apps.products.models import Product
from apps.reservations.helpers import allowed_actions
from apps.reservations.models import Reservation
from apps.users.models import CustomUser
from apps.users.serializers import EmployeeShortSerializer

QUANTITY = {
    "max_digits": QUANTITY_MAX_DIGITS,
    "decimal_places": QUANTITY_DECIMAL_PLACES,
}
MAX_COMMENT_LENGTH = 1000


class CompanyProductField(PrimaryKeyRelatedField):
    """Active product of the user's company."""

    def get_queryset(self) -> QuerySet[Product]:
        user: CustomUser = self.context["request"].user
        return Product.objects.filter(company_id=user.company_id)


class CompanyActiveWarehouseField(PrimaryKeyRelatedField):
    """Active warehouse of the user's company."""

    def get_queryset(self) -> QuerySet[Warehouse]:
        user: CustomUser = self.context["request"].user
        return Warehouse.objects.filter(
            company_id=user.company_id, is_active=True
        )


class ReservationSerializer(ModelSerializer):
    """Reservation request with names and what the user can do with it."""

    product = ProductBriefSerializer(read_only=True)
    source_warehouse = WarehouseBriefSerializer(read_only=True)
    destination_warehouse = WarehouseBriefSerializer(read_only=True)
    requested_by = EmployeeShortSerializer(read_only=True)
    reviewed_by = EmployeeShortSerializer(read_only=True)
    needs_delivery = BooleanField(read_only=True)
    is_awaiting_answer = BooleanField(read_only=True)
    source_available = DecimalField(read_only=True, **QUANTITY)
    actions = SerializerMethodField()

    class Meta:
        model = Reservation
        fields = (
            "id",
            "status",
            "delivery_status",
            "quantity",
            "comment",
            "review_comment",
            "product",
            "source_warehouse",
            "destination_warehouse",
            "requested_by",
            "reviewed_by",
            "needs_delivery",
            "is_awaiting_answer",
            "source_available",
            "created_at",
            "reviewed_at",
            "shipped_at",
            "delivered_at",
            "closed_at",
            "next_reminder_at",
            "last_reminder_at",
            "actions",
        )
        read_only_fields = fields

    def get_actions(self, reservation: Reservation) -> list[str]:
        """Buttons for the current user."""
        return allowed_actions(reservation, self.context["request"].user)


class ReservationListQuerySerializer(Serializer):
    """Filters of the reservation list."""

    BOXES = (
        ("review", _("Waiting for my review")),
        ("held", _("Reserved goods in my warehouse")),
        ("transfers", _("Deliveries between cities")),
        ("attention", _("Need attention")),
    )

    status = ListField(
        child=ChoiceField(choices=ReservationStatus.choices), required=False
    )
    delivery_status = ChoiceField(
        choices=DeliveryStatus.choices, required=False
    )
    box = ChoiceField(choices=BOXES, required=False)
    warehouse = CompanyActiveWarehouseField(
        queryset=Warehouse.objects.all(), required=False
    )
    search = CharField(
        required=False, allow_blank=True, max_length=Product.MAX_NAME_LENGTH
    )


class ReservationCreateSerializer(Serializer):
    """Seller's request: what, from which warehouse and how much."""

    product = CompanyProductField(queryset=Product.objects.all())
    source_warehouse = CompanyActiveWarehouseField(
        queryset=Warehouse.objects.all()
    )
    quantity = DecimalField(min_value=Decimal("0.001"), **QUANTITY)
    comment = CharField(
        required=False, allow_blank=True, default="",
        max_length=MAX_COMMENT_LENGTH,
    )

    def validate(self, attrs: dict[str, Any]) -> dict[str, Any]:
        """Strips the comment."""
        attrs["comment"] = attrs.get("comment", "").strip()
        return attrs


class ReviewCommentSerializer(Serializer):
    """Optional comment of the manager, e.g. the reason of a rejection."""

    comment = CharField(
        required=False, allow_blank=True, default="",
        max_length=MAX_COMMENT_LENGTH,
    )


class ReminderAnswerSerializer(Serializer):
    """Seller's answer to "is the product still needed?"."""

    still_needed = BooleanField()
