# Python modules
from typing import Any
from decimal import Decimal

# Django + DRF modules
from django.db.models import QuerySet
from django.core.exceptions import ValidationError as DjangoValidationError
from django.utils.translation import gettext_lazy as _
from rest_framework.serializers import (
    BooleanField,
    CharField,
    DecimalField,
    IntegerField,
    ModelSerializer,
    PrimaryKeyRelatedField,
    Serializer,
    URLField,
    ValidationError,
    ChoiceField,
)

# Project modules
from apps.abstracts.choices import StockMovementType, Unit
from apps.abstracts.helpers import to_drf_errors
from apps.abstracts.models import QUANTITY_DECIMAL_PLACES, QUANTITY_MAX_DIGITS
from apps.companies.models import Company, Warehouse
from apps.inventory.models import Stock, StockMovement
from apps.products.models import Category, Product
from apps.reservations.models import Reservation
from apps.users.models import CustomUser
from apps.users.serializers import EmployeeShortSerializer

QUANTITY_KWARGS = {
    "max_digits": QUANTITY_MAX_DIGITS,
    "decimal_places": QUANTITY_DECIMAL_PLACES,
    "read_only": True,
}


# Query Params
class CompanyQueryField(PrimaryKeyRelatedField):
    """Company the user may see: any for the platform admin, own for others."""

    def get_queryset(self) -> QuerySet[Company]:
        user: CustomUser = self.context["request"].user
        companies: QuerySet[Company] = Company.objects.filter(is_active=True)
        if user.role == CustomUser.Role.PLATFORM_ADMIN:
            return companies
        return companies.filter(pk=user.company_id)


class WarehouseQueryField(PrimaryKeyRelatedField):
    """Active warehouse of the user's company (any for the platform admin)."""

    def get_queryset(self) -> QuerySet[Warehouse]:
        user: CustomUser = self.context["request"].user
        warehouses: QuerySet[Warehouse] = Warehouse.objects.filter(
            is_active=True
        )
        if user.role == CustomUser.Role.PLATFORM_ADMIN:
            return warehouses
        return warehouses.filter(company_id=user.company_id)


class ProductListQuerySerializer(Serializer):
    """Product list query parameters serializer."""

    company = CompanyQueryField(
        queryset=Company.objects.all(),
        required=False,
        help_text=_(
            "Required for the platform admin. "
            "Other roles see only their own company."
        ),
    )
    warehouse = WarehouseQueryField(
        queryset=Warehouse.objects.all(),
        required=False,
        help_text=_("Only products that are in stock in this warehouse."),
    )
    is_reserved = BooleanField(
        required=False,
        allow_null=True,
        default=None,
        help_text=_(
            "true: products with reserved stock, false: without. "
            "Counted in the chosen warehouse or in all of them."
        ),
    )
    search = CharField(
        required=False,
        allow_blank=True,
        max_length=Product.MAX_NAME_LENGTH,
        help_text=_("Part of the SKU or the name."),
    )
    requested_by = CharField(
        required=False,
        allow_blank=True,
        max_length=(
            CustomUser.MAX_LAST_NAME_LENGTH
            + CustomUser.MAX_FIRST_NAME_LENGTH
            + 1
        ),
        help_text=_(
            "Full name or its part of the employee who requested "
            'an active reservation, e.g. "Ivanov Ivan".'
        ),
    )

    def validate(self, attrs: dict[str, Any]) -> dict[str, Any]:
        """Sets the company the list is limited to."""

        user: CustomUser = self.context["request"].user
        warehouse: Warehouse | None = attrs.get("warehouse")

        if user.role == CustomUser.Role.PLATFORM_ADMIN:
            company = attrs.get("company")
            if company is None and warehouse is not None:
                company = warehouse.company
            if company is None:
                raise ValidationError({
                    "company": [_("This field is required.")]
                })
        else:
            company = user.company

        if warehouse is not None and warehouse.company_id != company.id:
            raise ValidationError({
                "warehouse": [_("Warehouse belongs to another company")]
            })

        attrs["company"] = company
        attrs["search"] = attrs.get("search", "").strip()
        attrs["requested_by"] = attrs.get("requested_by", "").strip()
        return attrs


# List


class CategoryShortSerializer(ModelSerializer):
    """Category inside a product."""

    class Meta:
        model = Category
        fields = ("id", "name")
        read_only_fields = fields


class WarehouseShortSerializer(ModelSerializer):
    """Warehouse inside a product."""

    class Meta:
        model = Warehouse
        fields = ("id", "name")
        read_only_fields = fields


class ProductStockSerializer(ModelSerializer):
    """Quantity of a product in the warehouse."""

    warehouse = WarehouseShortSerializer(read_only=True)
    available_quantity = DecimalField(**QUANTITY_KWARGS)

    class Meta:
        model = Stock
        fields = (
            "warehouse",
            "quantity",
            "reserved_quantity",
            "available_quantity",
        )
        read_only_fields = fields


class ProductReservationSerializer(ModelSerializer):
    """Active reservation of the product: who requested it and how much."""

    requested_by = EmployeeShortSerializer(read_only=True)

    class Meta:
        model = Reservation
        fields = (
            "id",
            "status",
            "quantity",
            "source_warehouse",
            "destination_warehouse",
            "delivery_status",
            "requested_by",
            "created_at",
        )
        read_only_fields = fields


class ProductSerializer(ModelSerializer):
    """Product with it's stock."""

    category = CategoryShortSerializer(read_only=True)
    total_quantity = DecimalField(**QUANTITY_KWARGS)
    total_reserved = DecimalField(**QUANTITY_KWARGS)
    total_available = DecimalField(**QUANTITY_KWARGS)
    stocks = ProductStockSerializer(
        source="visible_stocks", many=True, read_only=True
    )
    reservations = ProductReservationSerializer(
        source="active_reservations", many=True, read_only=True
    )

    class Meta:
        model = Product
        fields = (
            "id",
            "sku",
            "name",
            "unit",
            "category",
            "is_active",
            "total_quantity",
            "total_reserved",
            "total_available",
            "stocks",
            "reservations",
        )
        read_only_fields = fields


class ProductPageSerializer(Serializer):
    """One page of the product list (for the API schema)."""

    count = IntegerField(read_only=True)
    next = URLField(read_only=True, allow_null=True)
    previous = URLField(read_only=True, allow_null=True)
    results = ProductSerializer(many=True, read_only=True)


# Create


class CompanyCategoryField(PrimaryKeyRelatedField):
    """Categories of user's company."""

    def get_queryset(self) -> QuerySet[Category]:
        user: CustomUser = self.context["request"].user
        return Category.objects.filter(
            company_id=user.company_id, is_active=True
        )


class ProductCreateSerializer(Serializer):
    """Serializer handling product POST requests."""

    sku = CharField(max_length=Product.MAX_SKU_LENGTH)
    name = CharField(max_length=Product.MAX_NAME_LENGTH)
    unit = ChoiceField(choices=Unit.choices, default=Unit.PIECE)
    category = CompanyCategoryField(
        queryset=Category.objects.all(), required=False, allow_null=True
    )

    def validate(self, attrs: dict[str, Any]) -> dict[str, Any]:
        """Builds the product and runs model validation and constraints."""
        user: CustomUser = self.context["request"].user
        product = Product(company_id=user.company_id, created_by=user, **attrs)
        try:
            product.full_clean()
        except DjangoValidationError as error:
            raise ValidationError(to_drf_errors(error))
        return {"product": product}


class StockReceiptSerializer(Serializer):
    """Serializer of a product's receipt to a warehouse."""

    warehouse = WarehouseQueryField(queryset=Warehouse.objects.all())
    quantity = DecimalField(
        max_digits=QUANTITY_MAX_DIGITS,
        decimal_places=QUANTITY_DECIMAL_PLACES,
        min_value=Decimal("0.001"),
    )
    comment = CharField(required=False, allow_blank=True, default="")

    def validate(self, attrs: dict[str, Any]) -> dict[str, Any]:
        """Builds a receipt movement for the product from the URL."""
        user: CustomUser = self.context["request"].user
        product: Product = self.context["object"]
        warehouse: Warehouse = attrs["warehouse"]

        if not product.is_active:
            raise ValidationError(_("Product is deactivated"))
        if (
            user.role == CustomUser.Role.WAREHOUSE_MANAGER
            and warehouse.id != user.warehouse_id
        ):
            raise ValidationError({
                "warehouse": [
                    _("You can manage products only to your warehouse")
                ]
            })

        movement: StockMovement = StockMovement(
            company_id=product.company_id,
            product=product,
            type=StockMovementType.RECEIPT,
            created_by=user,
            **attrs,
        )
        try:
            movement.full_clean()
        except DjangoValidationError as error:
            raise ValidationError(to_drf_errors(error))
        return {"movement": movement}
