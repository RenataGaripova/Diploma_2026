# Python modules
from typing import Any

# Django + DRF modules
from django.db.models import Q, QuerySet
from django.utils.translation import gettext_lazy as _
from drf_spectacular.utils import (
    OpenApiParameter,
    OpenApiResponse,
    extend_schema,
)
from rest_framework.decorators import action
from rest_framework.request import Request as DRFRequest
from rest_framework.response import Response as DRFResponse
from rest_framework.status import HTTP_201_CREATED
from rest_framework.viewsets import ViewSet

# Project modules
from apps.abstracts.decorators import find_object, validate_serializer_data
from apps.abstracts.serializers import page_serializer
from apps.abstracts.views import paginated, run_service
from apps.purchases import services
from apps.purchases.models import PurchaseRequest
from apps.purchases.serializers import (
    PurchaseCreateSerializer,
    PurchaseListQuerySerializer,
    PurchaseSerializer,
    PurchaseStatusSerializer,
)
from apps.users.models import CustomUser
from apps.users.permissions import (
    IsAdminOrManager,
    IsCompanyEmployee,
    IsSeller,
)

Role = CustomUser.Role


def visible_purchases(request: DRFRequest) -> QuerySet[PurchaseRequest]:
    """Seller: own; manager: to his warehouse; admin: all of the company."""
    user: CustomUser = request.user
    purchases = PurchaseRequest.objects.filter(
        company_id=user.company_id
    ).select_related(
        "product", "destination_warehouse", "requested_by", "reviewed_by"
    )
    if user.role == Role.SELLER:
        return purchases.filter(requested_by=user)
    if user.role == Role.WAREHOUSE_MANAGER:
        return purchases.filter(destination_warehouse_id=user.warehouse_id)
    if user.role == Role.ADMIN:
        return purchases
    return purchases.none()


class PurchaseViewSet(ViewSet):
    """Purchase requests."""

    NOT_FOUND_MSG = _("Purchase request not found.")

    lookup_value_regex = r"\d+"
    queryset = PurchaseRequest.objects.none()

    def get_permissions(self):
        """Seller creates; admin and managers change the status."""
        if self.action == "create":
            return [IsSeller()]
        if self.action == "set_status":
            return [IsAdminOrManager()]
        return [IsCompanyEmployee()]

    def respond(self, request: DRFRequest, status: int = 200):
        def build(purchase: PurchaseRequest) -> DRFResponse:
            fresh = visible_purchases(request).get(pk=purchase.pk)
            return DRFResponse(
                PurchaseSerializer(fresh, context={"request": request}).data,
                status=status,
            )
        return build

    @extend_schema(
        summary="List purchase requests",
        parameters=[
            PurchaseListQuerySerializer,
            OpenApiParameter(name="page", type=int, required=False),
        ],
        responses={200: page_serializer(
            "PurchasePageSerializer", PurchaseSerializer
        )},
    )
    @validate_serializer_data(PurchaseListQuerySerializer)
    def list(
        self, request: DRFRequest, validated_data: dict[str, Any], **kwargs
    ) -> DRFResponse:
        """Newest first."""
        purchases = visible_purchases(request)
        if validated_data.get("status"):
            purchases = purchases.filter(status__in=validated_data["status"])
        if validated_data.get("warehouse") is not None:
            purchases = purchases.filter(
                destination_warehouse=validated_data["warehouse"]
            )
        search = validated_data.get("search", "").strip()
        if search:
            purchases = purchases.filter(
                Q(product__name__icontains=search)
                | Q(product__sku__icontains=search)
                | Q(product_name__icontains=search)
            )
        return paginated(
            request, self, purchases.order_by("-created_at", "-pk"),
            PurchaseSerializer,
        )

    @extend_schema(summary="Purchase request details",
                   responses={200: PurchaseSerializer, 404: OpenApiResponse()})
    @find_object(visible_purchases, NOT_FOUND_MSG)
    def retrieve(
        self, request: DRFRequest, object: PurchaseRequest, **kwargs
    ) -> DRFResponse:
        return DRFResponse(
            PurchaseSerializer(object, context={"request": request}).data
        )

    @extend_schema(
        summary="Request a purchase (seller)",
        description="The goods are brought to the seller's warehouse.",
        request=PurchaseCreateSerializer,
        responses={201: PurchaseSerializer, 400: OpenApiResponse()},
    )
    @validate_serializer_data(PurchaseCreateSerializer)
    def create(
        self, request: DRFRequest, validated_data: dict[str, Any], **kwargs
    ) -> DRFResponse:
        """Creates the request and notifies admins and managers."""
        return run_service(
            lambda: services.create_purchase(
                request.user,
                quantity=validated_data["quantity"],
                product=validated_data.get("product"),
                product_name=validated_data["product_name"],
                comment=validated_data["comment"],
            ),
            self.respond(request, HTTP_201_CREATED),
        )

    @extend_schema(
        summary="Change the status (admin, manager of the warehouse)",
        description="\"Received\" does not change the stock: the manager "
        "records the receipt separately.",
        request=PurchaseStatusSerializer,
        responses={200: PurchaseSerializer},
    )
    @action(detail=True, methods=["post"], url_path="status")
    @find_object(visible_purchases, NOT_FOUND_MSG)
    @validate_serializer_data(PurchaseStatusSerializer)
    def set_status(
        self,
        request: DRFRequest,
        object: PurchaseRequest,
        validated_data: dict[str, Any],
        **kwargs: Any,
    ) -> DRFResponse:
        """Moves the request to the next status and notifies the seller."""
        return run_service(
            lambda: services.change_status(
                object.pk, request.user, validated_data["status"],
                validated_data["comment"].strip(),
            ),
            self.respond(request),
        )
