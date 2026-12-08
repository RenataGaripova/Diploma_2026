# Python modules
from decimal import Decimal
from typing import Any

# Django + DRF modules
from django.utils.translation import gettext_lazy as _
from rest_framework.serializers import (
    CharField,
    ChoiceField,
    DecimalField,
    ListField,
    ModelSerializer,
    Serializer,
    SerializerMethodField,
    ValidationError,
)

# Project modules
from apps.abstracts.choices import PurchaseStatus
from apps.abstracts.models import QUANTITY_DECIMAL_PLACES, QUANTITY_MAX_DIGITS
from apps.abstracts.serializers import (
    CompanyActiveWarehouseField,
    CompanyProductField,
    ProductBriefSerializer,
    WarehouseBriefSerializer,
)
from apps.companies.models import Warehouse
from apps.products.models import Product
from apps.purchases.models import PurchaseRequest
from apps.purchases.services import can_manage
from apps.users.serializers import EmployeeShortSerializer

QUANTITY = {
    "max_digits": QUANTITY_MAX_DIGITS,
    "decimal_places": QUANTITY_DECIMAL_PLACES,
}
MAX_COMMENT_LENGTH = 1000


class PurchaseSerializer(ModelSerializer):
    """Purchase request with names and the next possible statuses."""

    product = ProductBriefSerializer(read_only=True)
    display_name = CharField(read_only=True)
    destination_warehouse = WarehouseBriefSerializer(read_only=True)
    requested_by = EmployeeShortSerializer(read_only=True)
    reviewed_by = EmployeeShortSerializer(read_only=True)
    next_statuses = SerializerMethodField()

    class Meta:
        model = PurchaseRequest
        fields = (
            "id",
            "status",
            "product",
            "product_name",
            "display_name",
            "quantity",
            "comment",
            "review_comment",
            "destination_warehouse",
            "requested_by",
            "reviewed_by",
            "reviewed_at",
            "created_at",
            "updated_at",
            "next_statuses",
        )
        read_only_fields = fields

    def get_next_statuses(self, purchase: PurchaseRequest) -> list[str]:
        """Statuses the current user may set now."""
        user = self.context["request"].user
        if not can_manage(user, purchase):
            return []
        return [
            str(status)
            for status in PurchaseRequest.STATUS_TRANSITIONS.get(
                purchase.status, ()
            )
        ]


class PurchaseListQuerySerializer(Serializer):
    """Filters of the purchase list."""

    status = ListField(
        child=ChoiceField(choices=PurchaseStatus.choices), required=False
    )
    warehouse = CompanyActiveWarehouseField(
        queryset=Warehouse.objects.all(), required=False
    )
    search = CharField(required=False, allow_blank=True, max_length=255)


class PurchaseCreateSerializer(Serializer):
    """Seller: a catalog product or a name, and how much."""

    product = CompanyProductField(
        queryset=Product.objects.all(), required=False, allow_null=True
    )
    product_name = CharField(
        required=False, allow_blank=True, default="",
        max_length=PurchaseRequest.MAX_PRODUCT_NAME_LENGTH,
    )
    quantity = DecimalField(min_value=Decimal("0.001"), **QUANTITY)
    comment = CharField(
        required=False, allow_blank=True, default="",
        max_length=MAX_COMMENT_LENGTH,
    )

    def validate(self, attrs: dict[str, Any]) -> dict[str, Any]:
        attrs["product_name"] = attrs.get("product_name", "").strip()
        attrs["comment"] = attrs.get("comment", "").strip()
        if not attrs.get("product") and not attrs["product_name"]:
            raise ValidationError({
                "product": [_(
                    "Choose a product from the catalog or enter its name"
                )]
            })
        return attrs


class PurchaseStatusSerializer(Serializer):
    """New status and an optional comment."""

    status = ChoiceField(choices=[
        (value, label) for value, label in PurchaseStatus.choices
        if value != PurchaseStatus.PENDING
    ])
    comment = CharField(
        required=False, allow_blank=True, default="",
        max_length=MAX_COMMENT_LENGTH,
    )
