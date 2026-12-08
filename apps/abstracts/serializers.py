# Django + DRF modules
from django.db.models import QuerySet
from rest_framework.serializers import (
    CharField,
    IntegerField,
    ModelSerializer,
    PrimaryKeyRelatedField,
    Serializer,
    URLField,
)

# Project modules
from apps.companies.models import Warehouse
from apps.products.models import Product


class WarehouseBriefSerializer(ModelSerializer):
    """Warehouse with its city, inside other objects."""

    class Meta:
        model = Warehouse
        fields = ("id", "name", "city")
        read_only_fields = fields


class ProductBriefSerializer(ModelSerializer):
    """Product inside other objects."""

    unit_display = CharField(source="get_unit_display", read_only=True)

    class Meta:
        model = Product
        fields = ("id", "sku", "name", "unit", "unit_display")
        read_only_fields = fields


def page_serializer(name: str, item: type[Serializer]) -> type[Serializer]:
    """One page of a list (for the API schema)."""
    return type(
        name,
        (Serializer,),
        {
            "count": IntegerField(read_only=True),
            "next": URLField(read_only=True, allow_null=True),
            "previous": URLField(read_only=True, allow_null=True),
            "results": item(many=True, read_only=True),
        },
    )


class CompanyProductField(PrimaryKeyRelatedField):
    """Product of the user's company (the company comes from the account)."""

    def get_queryset(self) -> QuerySet[Product]:
        return Product.objects.filter(
            company_id=self.context["request"].user.company_id
        )


class CompanyActiveWarehouseField(PrimaryKeyRelatedField):
    """Active warehouse of the user's company."""

    def get_queryset(self) -> QuerySet[Warehouse]:
        return Warehouse.objects.filter(
            company_id=self.context["request"].user.company_id,
            is_active=True,
        )
