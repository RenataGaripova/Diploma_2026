# Python modules
from typing import Any

# Django + DRF modules
from django.conf import settings
from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import IntegrityError
from django.db.models import Count, Prefetch, Q, QuerySet
from django.utils.translation import gettext_lazy as _
from drf_spectacular.utils import OpenApiResponse, extend_schema
from rest_framework.decorators import action
from rest_framework.request import Request as DRFRequest
from rest_framework.response import Response as DRFResponse
from rest_framework.serializers import CharField, Serializer
from rest_framework.status import (
    HTTP_201_CREATED,
    HTTP_204_NO_CONTENT,
    HTTP_400_BAD_REQUEST,
    HTTP_404_NOT_FOUND,
)
from rest_framework.viewsets import ViewSet

# Project modules
from apps.abstracts.decorators import find_object, validate_serializer_data
from apps.abstracts.helpers import error_response, to_drf_errors
from apps.abstracts.views import run_service
from apps.companies import services
from apps.companies.models import Company, Warehouse
from apps.companies.serializers import (
    AdminInviteSerializer,
    CompanyCreateSerializer,
    CompanySerializer,
    SetPasswordSerializer,
    WarehouseListQuerySerializer,
    WarehouseSerializer,
)
from apps.users.models import CustomUser
from apps.users.permissions import (
    IsCompanyAdmin,
    IsCompanyEmployee,
    IsPlatformAdmin,
)

Role = CustomUser.Role
PHONE_ALREADY_INVITED = _("This phone already has a pending invitation")


def invite_url(request: DRFRequest, token: str) -> str:
    """Link to the Angular registration page (same rule as invitations)."""
    path = f"/invite/{token}"
    if settings.FRONTEND_URL:
        return f"{settings.FRONTEND_URL.rstrip('/')}{path}"
    return request.build_absolute_uri(path)


def company_warehouses(request: DRFRequest) -> QuerySet[Warehouse]:
    """Warehouses of the user's company with the number of employees."""
    return Warehouse.objects.filter(
        company_id=request.user.company_id
    ).annotate(
        employees_count=Count("employees", filter=Q(employees__is_active=True))
    )


def validation_response(error: DjangoValidationError) -> DRFResponse:
    """Model validation error as a DRF 400 response."""
    if hasattr(error, "error_dict"):
        return DRFResponse(to_drf_errors(error), status=HTTP_400_BAD_REQUEST)
    return error_response(" ".join(error.messages), HTTP_400_BAD_REQUEST)


class WarehouseViewSet(ViewSet):
    """Warehouses (cities) of the company: the admin adds and edits them."""

    NOT_FOUND_MSG = _("Warehouse not found.")

    lookup_value_regex = r"\d+"
    queryset = Warehouse.objects.none()

    def get_permissions(self):
        if self.action in ("create", "partial_update"):
            return [IsCompanyAdmin()]
        return [IsCompanyEmployee()]

    @extend_schema(summary="Warehouses of my company",
                   parameters=[WarehouseListQuerySerializer],
                   responses=WarehouseSerializer(many=True))
    @validate_serializer_data(WarehouseListQuerySerializer)
    def list(
        self, request: DRFRequest, validated_data: dict[str, Any], **kwargs
    ) -> DRFResponse:
        """Active warehouses; the admin may ask for all."""
        warehouses = company_warehouses(request)
        if not (
            validated_data["all"] and request.user.role == Role.ADMIN
        ):
            warehouses = warehouses.filter(is_active=True)
        return DRFResponse(WarehouseSerializer(
            warehouses.order_by("city", "name"), many=True
        ).data)

    @extend_schema(summary="Warehouse details",
                   responses={200: WarehouseSerializer, 404: OpenApiResponse()})
    @find_object(company_warehouses, NOT_FOUND_MSG)
    def retrieve(self, request: DRFRequest, object: Warehouse, **kwargs):
        return DRFResponse(WarehouseSerializer(object).data)

    @extend_schema(summary="Add a warehouse (admin)",
                   request=WarehouseSerializer,
                   responses={201: WarehouseSerializer})
    @validate_serializer_data(WarehouseSerializer)
    def create(
        self, request: DRFRequest, validated_data: dict[str, Any], **kwargs
    ) -> DRFResponse:
        try:
            warehouse = services.create_warehouse(request.user, validated_data)
        except DjangoValidationError as error:
            return validation_response(error)
        return DRFResponse(
            WarehouseSerializer(company_warehouses(request).get(
                pk=warehouse.pk
            )).data,
            status=HTTP_201_CREATED,
        )

    @extend_schema(summary="Edit or (de)activate a warehouse (admin)",
                   request=WarehouseSerializer,
                   responses={200: WarehouseSerializer})
    @find_object(company_warehouses, NOT_FOUND_MSG)
    @validate_serializer_data(WarehouseSerializer)
    def partial_update(
        self,
        request: DRFRequest,
        object: Warehouse,
        validated_data: dict[str, Any],
        **kwargs: Any,
    ) -> DRFResponse:
        def done(warehouse: Warehouse) -> DRFResponse:
            return DRFResponse(WarehouseSerializer(
                company_warehouses(request).get(pk=warehouse.pk)
            ).data)

        return run_service(
            lambda: services.update_warehouse(
                request.user, object, validated_data
            ),
            done,
        )


def owned_companies(request: DRFRequest) -> QuerySet[Company]:
    """All companies with counters (the owner sees every company)."""
    return Company.objects.annotate(
        warehouses_count=Count("warehouses", distinct=True),
        employees_count=Count(
            "users", filter=Q(users__is_active=True), distinct=True
        ),
    ).prefetch_related(Prefetch(
        "users",
        queryset=CustomUser.objects.filter(role=Role.ADMIN),
        to_attr="admin_list",
    ))


class CompanyLinkSerializer(Serializer):
    """Company and the one-time invitation link of its admin."""

    company = CompanySerializer(read_only=True)
    invite_url = CharField(read_only=True)


class PlatformCompanyViewSet(ViewSet):
    """Service owner: companies, their admins, connecting and disconnecting."""

    NOT_FOUND_MSG = _("Company not found.")

    permission_classes = (IsPlatformAdmin,)
    lookup_value_regex = r"\d+"
    queryset = Company.objects.none()

    def company_data(self, request: DRFRequest, company: Company) -> dict:
        return CompanySerializer(
            owned_companies(request).get(pk=company.pk)
        ).data

    @extend_schema(summary="All companies (owner)",
                   responses=CompanySerializer(many=True))
    def list(self, request: DRFRequest) -> DRFResponse:
        return DRFResponse(CompanySerializer(
            owned_companies(request).order_by("name"), many=True
        ).data)

    @extend_schema(summary="Company details (owner)",
                   responses={200: CompanySerializer})
    @find_object(owned_companies, NOT_FOUND_MSG)
    def retrieve(self, request: DRFRequest, object: Company, **kwargs):
        return DRFResponse(CompanySerializer(object).data)

    @extend_schema(
        summary="Create a company and invite its first admin (owner)",
        description="The link is shown only in this response.",
        request=CompanyCreateSerializer,
        responses={201: CompanyLinkSerializer, 400: OpenApiResponse()},
    )
    @validate_serializer_data(CompanyCreateSerializer)
    def create(
        self, request: DRFRequest, validated_data: dict[str, Any], **kwargs
    ) -> DRFResponse:
        try:
            company, _invitation, token = services.create_company(
                request.user, validated_data["name"],
                validated_data["admin_phone"],
            )
        except DjangoValidationError as error:
            response = validation_response(error)
            if "phone" in response.data:
                response.data["admin_phone"] = response.data.pop("phone")
            return response
        except IntegrityError:
            return DRFResponse({"admin_phone": [PHONE_ALREADY_INVITED]},
                               status=HTTP_400_BAD_REQUEST)
        return DRFResponse({
            "company": self.company_data(request, company),
            "invite_url": invite_url(request, token),
        }, status=HTTP_201_CREATED)

    @extend_schema(summary="Invite another admin (owner)",
                   request=AdminInviteSerializer,
                   responses={201: CompanyLinkSerializer})
    @action(detail=True, methods=["post"], url_path="invite-admin")
    @find_object(owned_companies, NOT_FOUND_MSG)
    @validate_serializer_data(AdminInviteSerializer)
    def invite_admin(
        self,
        request: DRFRequest,
        object: Company,
        validated_data: dict[str, Any],
        **kwargs: Any,
    ) -> DRFResponse:
        try:
            _invitation, token = services.invite_admin(
                request.user, object, validated_data["phone"]
            )
        except DjangoValidationError as error:
            return validation_response(error)
        except IntegrityError:
            return DRFResponse({"phone": [PHONE_ALREADY_INVITED]},
                               status=HTTP_400_BAD_REQUEST)
        return DRFResponse({
            "company": self.company_data(request, object),
            "invite_url": invite_url(request, token),
        }, status=HTTP_201_CREATED)

    @extend_schema(summary="Connect the company (owner)", request=None,
                   responses={200: CompanySerializer})
    @action(detail=True, methods=["post"])
    @find_object(owned_companies, NOT_FOUND_MSG)
    def activate(self, request: DRFRequest, object: Company, **kwargs):
        services.set_company_active(request.user, object, True)
        return DRFResponse(self.company_data(request, object))

    @extend_schema(summary="Disconnect the company (owner)",
                   description="Its employees can no longer log in.",
                   request=None, responses={200: CompanySerializer})
    @action(detail=True, methods=["post"])
    @find_object(owned_companies, NOT_FOUND_MSG)
    def deactivate(self, request: DRFRequest, object: Company, **kwargs):
        services.set_company_active(request.user, object, False)
        return DRFResponse(self.company_data(request, object))

    @extend_schema(
        summary="Set a temporary password for a company admin (owner)",
        request=SetPasswordSerializer,
        responses={204: None, 404: OpenApiResponse()},
    )
    @action(detail=True, methods=["post"],
            url_path=r"admins/(?P<admin_id>\d+)/set-password")
    @find_object(owned_companies, NOT_FOUND_MSG)
    @validate_serializer_data(SetPasswordSerializer)
    def set_admin_password(
        self,
        request: DRFRequest,
        object: Company,
        validated_data: dict[str, Any],
        admin_id: str,
        **kwargs: Any,
    ) -> DRFResponse:
        admin = CustomUser.objects.filter(
            pk=admin_id, company=object, role=Role.ADMIN
        ).first()
        if admin is None:
            return error_response(_("Admin not found."), HTTP_404_NOT_FOUND)
        try:
            services.set_password(
                request.user, admin, validated_data["password"]
            )
        except DjangoValidationError as error:
            return DRFResponse({"password": list(error.messages)},
                               status=HTTP_400_BAD_REQUEST)
        return DRFResponse(status=HTTP_204_NO_CONTENT)
