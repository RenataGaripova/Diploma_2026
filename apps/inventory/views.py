# Python modules
from typing import Any, Callable

# Django + DRF modules
from django.db.models import Q
from django.http import HttpResponse
from django.utils.timezone import localdate
from drf_spectacular.types import OpenApiTypes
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
from apps.abstracts.decorators import validate_serializer_data
from apps.abstracts.serializers import page_serializer
from apps.abstracts.views import paginated, run_service
from apps.inventory import services
from apps.inventory.export import XLSX_CONTENT_TYPE, stock_workbook
from apps.inventory.helpers import company_stock, visible_movements
from apps.inventory.models import Stock, StockMovement
from apps.inventory.serializers import (
    MovementListQuerySerializer,
    MovementSerializer,
    StockAdjustSerializer,
    StockListQuerySerializer,
    StockMinLevelSerializer,
    StockRowSerializer,
    StockWriteOffSerializer,
)
from apps.users.permissions import (
    IsAdminOrManager,
    IsCompanyAdmin,
    IsCompanyEmployee,
    IsWarehouseManager,
)


def stock_row_response(
    request: DRFRequest, status: int = 200
) -> Callable[[Any], DRFResponse]:
    """Responds with the fresh stock row of the operation's product."""

    def build(result: StockMovement | Stock) -> DRFResponse:
        row = company_stock(request).get(
            product_id=result.product_id, warehouse_id=result.warehouse_id
        )
        return DRFResponse(StockRowSerializer(row).data, status=status)

    return build


class StockViewSet(ViewSet):
    """Stock by warehouse; corrections and write-offs by the manager."""

    queryset = Stock.objects.none()

    def get_permissions(self):
        """Everybody in the company reads; only managers change."""
        if self.action in ("adjust", "write_off", "min_level"):
            return [IsWarehouseManager()]
        if self.action == "export":
            return [IsCompanyAdmin()]
        return [IsCompanyEmployee()]

    @extend_schema(
        summary="Stock by product and warehouse",
        description="All active warehouses of the company. low=true: at or "
        "below the minimum level; in_stock=true: quantity > 0.",
        parameters=[
            StockListQuerySerializer,
            OpenApiParameter(name="page", type=int, required=False),
            OpenApiParameter(name="page_size", type=int, required=False),
        ],
        responses={200: page_serializer(
            "StockPageSerializer", StockRowSerializer
        )},
    )
    @validate_serializer_data(StockListQuerySerializer)
    def list(
        self, request: DRFRequest, validated_data: dict[str, Any], **kwargs
    ) -> DRFResponse:
        """Stock rows, by product name then city."""
        rows = company_stock(request)
        if validated_data.get("warehouse") is not None:
            rows = rows.filter(warehouse=validated_data["warehouse"])
        search = validated_data.get("search", "").strip()
        if search:
            rows = rows.filter(
                Q(product__name__icontains=search)
                | Q(product__sku__icontains=search)
            )
        if validated_data["low"]:
            rows = rows.filter(is_low=True)
        if validated_data["in_stock"]:
            rows = rows.filter(quantity__gt=0)
        rows = rows.order_by(
            "product__name", "warehouse__city", "warehouse__name"
        )
        return paginated(request, self, rows, StockRowSerializer)

    @extend_schema(
        summary="Download stock of all warehouses as Excel (admin)",
        responses={(200, XLSX_CONTENT_TYPE): OpenApiTypes.BINARY},
    )
    @action(detail=False, methods=["get"])
    def export(self, request: DRFRequest, **kwargs) -> HttpResponse:
        """xlsx file; filters of the page do not apply."""
        rows = company_stock(request).order_by(
            "product__name", "warehouse__city", "warehouse__name"
        )
        response = HttpResponse(
            stock_workbook(rows), content_type=XLSX_CONTENT_TYPE
        )
        response["Content-Disposition"] = (
            f'attachment; filename="ostatki-{localdate():%Y-%m-%d}.xlsx"'
        )
        return response

    @extend_schema(
        summary="Correct the quantity after a count (manager)",
        request=StockAdjustSerializer,
        responses={201: StockRowSerializer, 400: OpenApiResponse()},
    )
    @action(detail=False, methods=["post"])
    @validate_serializer_data(StockAdjustSerializer)
    def adjust(
        self, request: DRFRequest, validated_data: dict[str, Any], **kwargs
    ) -> DRFResponse:
        """Writes an adjustment to the journal of the manager's warehouse."""
        return run_service(
            lambda: services.adjust(
                request.user, validated_data["product"],
                validated_data["quantity"],
                validated_data["comment"].strip(),
            ),
            stock_row_response(request, HTTP_201_CREATED),
        )

    @extend_schema(
        summary="Write off defective goods (manager)",
        request=StockWriteOffSerializer,
        responses={201: StockRowSerializer, 400: OpenApiResponse()},
    )
    @action(detail=False, methods=["post"], url_path="write-off")
    @validate_serializer_data(StockWriteOffSerializer)
    def write_off(
        self, request: DRFRequest, validated_data: dict[str, Any], **kwargs
    ) -> DRFResponse:
        """Only available (not reserved) goods can be written off."""
        return run_service(
            lambda: services.write_off_defect(
                request.user, validated_data["product"],
                validated_data["quantity"],
                validated_data["comment"].strip(),
            ),
            stock_row_response(request, HTTP_201_CREATED),
        )

    @extend_schema(
        summary="Set the low-stock level (manager)",
        request=StockMinLevelSerializer,
        responses={200: StockRowSerializer},
    )
    @action(detail=False, methods=["post"], url_path="min-level")
    @validate_serializer_data(StockMinLevelSerializer)
    def min_level(
        self, request: DRFRequest, validated_data: dict[str, Any], **kwargs
    ) -> DRFResponse:
        """Low-stock warnings start at this level."""
        return run_service(
            lambda: services.set_min_quantity(
                request.user, validated_data["product"],
                validated_data["min_quantity"],
            ),
            stock_row_response(request),
        )


class MovementViewSet(ViewSet):
    """Journal of stock movements: manager (own warehouse) and admin."""

    permission_classes = (IsAdminOrManager,)
    queryset = StockMovement.objects.none()

    @extend_schema(
        summary="Movement journal",
        parameters=[
            MovementListQuerySerializer,
            OpenApiParameter(name="page", type=int, required=False),
            OpenApiParameter(name="page_size", type=int, required=False),
        ],
        responses={200: page_serializer(
            "MovementPageSerializer", MovementSerializer
        )},
    )
    @validate_serializer_data(MovementListQuerySerializer)
    def list(
        self, request: DRFRequest, validated_data: dict[str, Any], **kwargs
    ) -> DRFResponse:
        """Newest first."""
        movements = visible_movements(request)
        for field in ("warehouse", "product", "type"):
            if validated_data.get(field) is not None:
                movements = movements.filter(**{field: validated_data[field]})
        if validated_data.get("date_from"):
            movements = movements.filter(
                created_at__date__gte=validated_data["date_from"]
            )
        if validated_data.get("date_to"):
            movements = movements.filter(
                created_at__date__lte=validated_data["date_to"]
            )
        search = validated_data.get("search", "").strip()
        if search:
            movements = movements.filter(
                Q(product__name__icontains=search)
                | Q(product__sku__icontains=search)
            )
        return paginated(
            request, self, movements.order_by("-created_at", "-pk"),
            MovementSerializer,
        )
