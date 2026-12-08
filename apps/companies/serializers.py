# Python modules
from typing import Any

# Django + DRF modules
from django.utils.translation import gettext_lazy as _
from rest_framework.serializers import (
    BooleanField,
    CharField,
    IntegerField,
    ModelSerializer,
    Serializer,
    ValidationError,
)

# Project modules
from apps.companies.models import Company, Warehouse
from apps.users.models import CustomUser
from apps.users.serializers import EmployeeShortSerializer


class WarehouseSerializer(ModelSerializer):
    """Warehouse of the company (city is free text set by the admin)."""

    employees_count = IntegerField(read_only=True, default=0)

    class Meta:
        model = Warehouse
        fields = (
            "id", "name", "city", "address", "is_active", "employees_count",
            "created_at",
        )
        read_only_fields = ("id", "employees_count", "created_at")

    def validate(self, attrs: dict[str, Any]) -> dict[str, Any]:
        for field in ("name", "city", "address"):
            if field in attrs:
                attrs[field] = attrs[field].strip()
        for field in ("name", "city"):
            if field in attrs and not attrs[field]:
                raise ValidationError({field: [_("This field is required.")]})
        return attrs


class WarehouseListQuerySerializer(Serializer):
    """?all=true also shows deactivated warehouses (admin)."""

    all = BooleanField(required=False, default=False)


class CompanySerializer(ModelSerializer):
    """Company for the service owner, with counters and admins."""

    warehouses_count = IntegerField(read_only=True, default=0)
    employees_count = IntegerField(read_only=True, default=0)
    admins = EmployeeShortSerializer(
        source="admin_list", many=True, read_only=True, default=list
    )

    class Meta:
        model = Company
        fields = (
            "id", "name", "is_active", "warehouses_count", "employees_count",
            "admins", "created_at",
        )
        read_only_fields = fields


class CompanyCreateSerializer(Serializer):
    """New company and the phone of its first admin."""

    name = CharField(max_length=Company.MAX_NAME_LENGTH)
    admin_phone = CharField(max_length=CustomUser.MAX_PHONE_LENGTH)

    def validate_name(self, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValidationError(_("This field is required."))
        return value


class AdminInviteSerializer(Serializer):
    """Phone of another admin of the company."""

    phone = CharField(max_length=CustomUser.MAX_PHONE_LENGTH)


class SetPasswordSerializer(Serializer):
    """Temporary password set by the admin (or the owner for admins)."""

    password = CharField(write_only=True, trim_whitespace=False)
