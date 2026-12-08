"""Employees of the company, managed by its admin."""

# Python modules
from typing import Any

# Django + DRF modules
from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import transaction
from django.db.models import Q, QuerySet
from django.utils.translation import gettext_lazy as _
from drf_spectacular.utils import OpenApiResponse, extend_schema
from rest_framework.decorators import action
from rest_framework.request import Request as DRFRequest
from rest_framework.response import Response as DRFResponse
from rest_framework.serializers import (
    BooleanField,
    CharField,
    ChoiceField,
    ModelSerializer,
    Serializer,
)
from rest_framework.status import HTTP_204_NO_CONTENT, HTTP_400_BAD_REQUEST
from rest_framework.viewsets import ViewSet

# Project modules
from apps.abstracts.choices import HistoryEvent
from apps.abstracts.decorators import find_object, validate_serializer_data
from apps.abstracts.helpers import error_response, to_drf_errors
from apps.abstracts.serializers import CompanyActiveWarehouseField
from apps.companies.models import Warehouse
from apps.companies.services import set_password
from apps.companies.serializers import SetPasswordSerializer
from apps.history.models import History
from apps.users.models import CustomUser
from apps.users.permissions import IsCompanyAdmin
from apps.users.serializers import UserWarehouseSerializer

Role = CustomUser.Role
COMPANY_ROLES = [
    (value, label) for value, label in Role.choices
    if value != Role.PLATFORM_ADMIN
]


class EmployeeSerializer(ModelSerializer):
    """Employee card for the admin."""

    full_name = CharField(read_only=True)
    warehouse = UserWarehouseSerializer(read_only=True)

    class Meta:
        model = CustomUser
        fields = (
            "id", "phone", "first_name", "last_name", "full_name",
            "job_title", "role", "warehouse", "is_active", "last_login",
            "created_at",
        )
        read_only_fields = fields


class EmployeeListQuerySerializer(Serializer):
    """Filters of the employee list."""

    role = ChoiceField(choices=COMPANY_ROLES, required=False)
    warehouse = CompanyActiveWarehouseField(
        queryset=Warehouse.objects.all(), required=False
    )
    active = BooleanField(required=False, allow_null=True, default=None)
    search = CharField(required=False, allow_blank=True, max_length=130)


class EmployeeUpdateSerializer(Serializer):
    """What the admin may change: names, job title, role, warehouse."""

    first_name = CharField(max_length=CustomUser.MAX_FIRST_NAME_LENGTH,
                           required=False)
    last_name = CharField(max_length=CustomUser.MAX_LAST_NAME_LENGTH,
                          required=False)
    job_title = CharField(max_length=CustomUser.MAX_JOB_TITLE_LENGTH,
                          required=False, allow_blank=True)
    role = ChoiceField(choices=COMPANY_ROLES, required=False)
    warehouse = CompanyActiveWarehouseField(
        queryset=Warehouse.objects.all(), required=False, allow_null=True
    )


def company_employees(request: DRFRequest) -> QuerySet[CustomUser]:
    """Employees of the admin's company."""
    return CustomUser.objects.filter(
        company_id=request.user.company_id
    ).select_related("warehouse")


class EmployeeViewSet(ViewSet):
    """Company admin: list, edit, activate and deactivate employees."""

    NOT_FOUND_MSG = _("Employee not found.")
    SELF_MSG = _("You can not change your own role or access.")

    permission_classes = (IsCompanyAdmin,)
    lookup_value_regex = r"\d+"
    queryset = CustomUser.objects.none()

    @extend_schema(summary="Employees of my company",
                   parameters=[EmployeeListQuerySerializer],
                   responses=EmployeeSerializer(many=True))
    @validate_serializer_data(EmployeeListQuerySerializer)
    def list(
        self, request: DRFRequest, validated_data: dict[str, Any], **kwargs
    ) -> DRFResponse:
        employees = company_employees(request)
        if validated_data.get("role"):
            employees = employees.filter(role=validated_data["role"])
        if validated_data.get("warehouse") is not None:
            employees = employees.filter(warehouse=validated_data["warehouse"])
        if validated_data.get("active") is not None:
            employees = employees.filter(is_active=validated_data["active"])
        for word in validated_data.get("search", "").split():
            employees = employees.filter(
                Q(first_name__icontains=word) | Q(last_name__icontains=word)
                | Q(phone__icontains=word)
            )
        return DRFResponse(EmployeeSerializer(
            employees.order_by("last_name", "first_name"), many=True
        ).data)

    @extend_schema(summary="Employee details",
                   responses={200: EmployeeSerializer, 404: OpenApiResponse()})
    @find_object(company_employees, NOT_FOUND_MSG)
    def retrieve(self, request: DRFRequest, object: CustomUser, **kwargs):
        return DRFResponse(EmployeeSerializer(object).data)

    @extend_schema(summary="Edit an employee: role, warehouse, names",
                   request=EmployeeUpdateSerializer,
                   responses={200: EmployeeSerializer})
    @find_object(company_employees, NOT_FOUND_MSG)
    @validate_serializer_data(EmployeeUpdateSerializer)
    def partial_update(
        self,
        request: DRFRequest,
        object: CustomUser,
        validated_data: dict[str, Any],
        **kwargs: Any,
    ) -> DRFResponse:
        """Changes are checked by the model and written to the history."""
        employee = object
        if employee.pk == request.user.pk and (
            "role" in validated_data or "warehouse" in validated_data
        ):
            return error_response(self.SELF_MSG, HTTP_400_BAD_REQUEST)

        old_role, old_warehouse = employee.role, employee.warehouse_id
        for field, value in validated_data.items():
            setattr(employee, field, value.strip()
                    if isinstance(value, str) else value)
        try:
            employee.full_clean()
        except DjangoValidationError as error:
            return DRFResponse(to_drf_errors(error),
                               status=HTTP_400_BAD_REQUEST)

        with transaction.atomic():
            employee.save()
            details = {"changed": sorted(validated_data)}
            if employee.role != old_role:
                History.objects.log(
                    HistoryEvent.USER_ROLE_CHANGED, request.user, employee,
                    details={"from": old_role, "to": employee.role},
                )
            if employee.warehouse_id != old_warehouse:
                History.objects.log(
                    HistoryEvent.USER_WAREHOUSE_CHANGED, request.user,
                    employee,
                    details={"from": old_warehouse,
                             "to": employee.warehouse_id},
                )
            if set(validated_data) - {"role", "warehouse"}:
                History.objects.log(
                    HistoryEvent.USER_UPDATED, request.user, employee,
                    details=details,
                )
        return DRFResponse(EmployeeSerializer(employee).data)

    def _set_active(
        self, request: DRFRequest, employee: CustomUser, is_active: bool
    ) -> DRFResponse:
        if employee.pk == request.user.pk:
            return error_response(self.SELF_MSG, HTTP_400_BAD_REQUEST)
        if employee.is_active != is_active:
            with transaction.atomic():
                employee.is_active = is_active
                employee.save(update_fields=("is_active", "updated_at"))
                History.objects.log(
                    HistoryEvent.USER_ACTIVATED if is_active
                    else HistoryEvent.USER_DEACTIVATED,
                    request.user, employee,
                )
        return DRFResponse(EmployeeSerializer(employee).data)

    @extend_schema(summary="Deactivate: the employee can not log in",
                   request=None, responses={200: EmployeeSerializer})
    @action(detail=True, methods=["post"])
    @find_object(company_employees, NOT_FOUND_MSG)
    def deactivate(self, request: DRFRequest, object: CustomUser, **kwargs):
        return self._set_active(request, object, False)

    @extend_schema(summary="Activate again", request=None,
                   responses={200: EmployeeSerializer})
    @action(detail=True, methods=["post"])
    @find_object(company_employees, NOT_FOUND_MSG)
    def activate(self, request: DRFRequest, object: CustomUser, **kwargs):
        return self._set_active(request, object, True)

    @extend_schema(
        summary="Set a temporary password",
        description="The employee's current sessions stop working.",
        request=SetPasswordSerializer, responses={204: None},
    )
    @action(detail=True, methods=["post"], url_path="set-password")
    @find_object(company_employees, NOT_FOUND_MSG)
    @validate_serializer_data(SetPasswordSerializer)
    def set_password(
        self,
        request: DRFRequest,
        object: CustomUser,
        validated_data: dict[str, Any],
        **kwargs: Any,
    ) -> DRFResponse:
        try:
            set_password(request.user, object, validated_data["password"])
        except DjangoValidationError as error:
            return DRFResponse({"password": list(error.messages)},
                               status=HTTP_400_BAD_REQUEST)
        return DRFResponse(status=HTTP_204_NO_CONTENT)
