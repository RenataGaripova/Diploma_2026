# Python modules
from decimal import Decimal
from typing import Any

# Django + DRF modules
from django.utils.translation import gettext_lazy as _
from rest_framework.serializers import (
    BooleanField,
    CharField,
    ChoiceField,
    DateField,
    DecimalField,
    ModelSerializer,
    Serializer,
    ValidationError,
)

# Project modules
from apps.abstracts.choices import StockMovementType
from apps.abstracts.models import QUANTITY_DECIMAL_PLACES, QUANTITY_MAX_DIGITS
from apps.abstracts.serializers import (
    CompanyActiveWarehouseField,
    CompanyProductField,
    ProductBriefSerializer,
    WarehouseBriefSerializer,
)
from apps.companies.models import Warehouse
from apps.inventory.models import Stock, StockMovement
from apps.products.models import Product
from apps.users.serializers import EmployeeShortSerializer

QUANTITY = {
    "max_digits": QUANTITY_MAX_DIGITS,
    "decimal_places": QUANTITY_DECIMAL_PLACES,
}
MAX_COMMENT_LENGTH = 1000


class StockRowSerializer(ModelSerializer):
    """Stock of one product in one warehouse."""

    product = ProductBriefSerializer(read_only=True)
    warehouse = WarehouseBriefSerializer(read_only=True)
    available_quantity = DecimalField(
        source="available", read_only=True, **QUANTITY
    )
    is_low = BooleanField(read_only=True)

    class Meta:
        model = Stock
        fields = (
            "product",
            "warehouse",
            "quantity",
            "reserved_quantity",
            "available_quantity",
            "min_quantity",
            "is_low",
            "updated_at",
        )
        read_only_fields = fields


class StockListQuerySerializer(Serializer):
    """Filters of the stock list."""

    warehouse = CompanyActiveWarehouseField(
        queryset=Warehouse.objects.all(), required=False
    )
    search = CharField(
        required=False, allow_blank=True, max_length=Product.MAX_NAME_LENGTH
    )
    low = BooleanField(required=False, default=False)
    in_stock = BooleanField(required=False, default=False)


class ActiveProductMixin:
    """Validates that the product is active."""

    def validate_product(self, product: Product) -> Product:
        if not product.is_active:
            raise ValidationError(_("Product is deactivated"))
        return product


class StockAdjustSerializer(ActiveProductMixin, Serializer):
    """Counted quantity after an inventory check."""

    product = CompanyProductField(queryset=Product.objects.all())
    quantity = DecimalField(min_value=Decimal("0"), **QUANTITY)
    comment = CharField(max_length=MAX_COMMENT_LENGTH)


class StockWriteOffSerializer(ActiveProductMixin, Serializer):
    """Defective goods to write off."""

    product = CompanyProductField(queryset=Product.objects.all())
    quantity = DecimalField(min_value=Decimal("0.001"), **QUANTITY)
    comment = CharField(max_length=MAX_COMMENT_LENGTH)


class StockMinLevelSerializer(Serializer):
    """Low-stock level; null removes it."""

    product = CompanyProductField(queryset=Product.objects.all())
    min_quantity = DecimalField(
        min_value=Decimal("0"), allow_null=True, **QUANTITY
    )


class MovementSerializer(ModelSerializer):
    """Journal entry: who, when, what and by how much."""

    product = ProductBriefSerializer(read_only=True)
    warehouse = WarehouseBriefSerializer(read_only=True)
    created_by = EmployeeShortSerializer(read_only=True)

    class Meta:
        model = StockMovement
        fields = (
            "id",
            "type",
            "quantity",
            "product",
            "warehouse",
            "reservation",
            "comment",
            "created_by",
            "created_at",
        )
        read_only_fields = fields


class MovementListQuerySerializer(Serializer):
    """Filters of the movement journal."""

    warehouse = CompanyActiveWarehouseField(
        queryset=Warehouse.objects.all(), required=False
    )
    product = CompanyProductField(
        queryset=Product.objects.all(), required=False
    )
    type = ChoiceField(choices=StockMovementType.choices, required=False)
    date_from = DateField(required=False)
    date_to = DateField(required=False)
    search = CharField(
        required=False, allow_blank=True, max_length=Product.MAX_NAME_LENGTH
    )

    def validate(self, attrs: dict[str, Any]) -> dict[str, Any]:
        if (
            attrs.get("date_from") and attrs.get("date_to")
            and attrs["date_from"] > attrs["date_to"]
        ):
            raise ValidationError({"date_to": _("Must not be before date_from.")})
        return attrs
