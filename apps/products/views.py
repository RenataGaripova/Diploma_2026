# Python modules
from typing import Any, Optional

# Django + DRF modules
from django.db.models import (
    Exists,
    OuterRef,
    Q,
)
from django.db import IntegrityError, transaction
from drf_spectacular.utils import (
    OpenApiParameter,
    OpenApiResponse,
    extend_schema,
)
from django.utils.translation import gettext_lazy as _
from rest_framework.exceptions import NotFound
from rest_framework.decorators import action
from rest_framework.request import Request as DRFRequest
from rest_framework.response import Response as DRFResponse
from rest_framework.status import (
    HTTP_404_NOT_FOUND,
    HTTP_400_BAD_REQUEST,
    HTTP_201_CREATED,
)
from rest_framework.viewsets import ViewSet

# Project modules
from apps.abstracts.choices import HistoryEvent
from apps.abstracts.decorators import find_object, validate_serializer_data
from apps.abstracts.helpers import error_response
from apps.abstracts.pagination import ProductPagination
from apps.companies.models import Warehouse
from apps.history.models import History
from apps.inventory.models import Stock, StockMovement
from apps.products.helpers import (
    active_reservations,
    visible_products,
    visible_products_with_stock,
    with_stock,
)
from apps.products.models import Product
from apps.products.serializers import (
    ProductCreateSerializer,
    ProductListQuerySerializer,
    ProductPageSerializer,
    ProductSerializer,
    ProductStockSerializer,
    StockReceiptSerializer,
)
from apps.users.permissions import IsAdminOrManager, IsWarehouseManager


class ProductViewSet(ViewSet):
    """ViewSet handling requests to Product's table."""

    PRODUCT_NOT_FOUND_MSG = _("Product not found.")
    SKU_TAKEN_MSG = _("Product with this SKU already exists in the company")

    lookup_value_regex = r"\d+"  # only numeric
    queryset = Product.objects.none()

    def get_permissions(self):
        """
        Returns permission for method.
        GET for everyone;
        POST a product for the admin and warehouse managers (SPEC: the
        manager "adds new products").
        """
        if self.action == "create":
            return [IsAdminOrManager()]
        return super().get_permissions()

    @extend_schema(
        summary="List products",
        description="Filters: company (platform admin), warehouse, "
        "is_reserved, requested_by; search by SKU or name. "
        "Sorted by name.",
        parameters=[
            ProductListQuerySerializer,
            OpenApiParameter(name="page", type=int, required=False),
            OpenApiParameter(
                name="page_size",
                type=int,
                required=False,
                description="Default 20, max 100.",
            ),
        ],
        responses={
            200: ProductPageSerializer,
            400: OpenApiResponse(description="Invalid query parameters."),
            404: OpenApiResponse(description="Page does not exist."),
        },
    )
    @validate_serializer_data(ProductListQuerySerializer)
    def list(
        self,
        request: DRFRequest,
        validated_data: dict[str, Any],
        **kwargs: Any,
    ) -> DRFResponse:
        """Returns a filtered list of products."""
        warehouse: Optional[Warehouse] = validated_data.get("warehouse")
        is_reserved: Optional[bool] = validated_data.get("is_reserved")
        search: str = validated_data.get("search")
        requested_by: str = validated_data.get("requested_by")

        products = visible_products(request).filter(
            company=validated_data["company"]
        )

        if warehouse is not None:
            products = products.filter(
                Exists(
                    Stock.objects.filter(
                        product=OuterRef("pk"),
                        warehouse=warehouse,
                        quantity__gt=0,
                    )
                )
            )

        if is_reserved is not None:
            reserved_stock = Stock.objects.filter(
                product=OuterRef("pk"),
                warehouse__is_active=True,
                reserved_quantity__gt=0,
            )

            if warehouse is not None:
                reserved_stock = reserved_stock.filter(warehouse=warehouse)
            products = products.filter(
                Exists(reserved_stock)
                if is_reserved
                else ~Exists(reserved_stock)
            )

        if requested_by:
            requested = active_reservations(warehouse).filter(
                product=OuterRef("pk")
            )
            for word in requested_by.split():
                requested = requested.filter(
                    Q(requested_by__first_name__icontains=word)
                    | Q(requested_by__last_name__icontains=word)
                )
            products = products.filter(Exists(requested))

        if search:
            products = products.filter(
                Q(sku__icontains=search) | Q(name__icontains=search)
            )

        products = with_stock(products, warehouse).order_by("name", "pk")

        paginator = ProductPagination()
        try:
            page = paginator.paginate_queryset(products, request, view=self)
        except NotFound as error:
            return error_response(error.detail, HTTP_404_NOT_FOUND)
        return paginator.get_paginated_response(
            ProductSerializer(page, many=True).data
        )

    @extend_schema(
        summary="Product details",
        description="Stock and active reservations in all active "
        "warehouses of the company.",
        responses={
            200: ProductSerializer,
            404: OpenApiResponse(description="Product not found."),
        },
    )
    @find_object(visible_products_with_stock, PRODUCT_NOT_FOUND_MSG)
    def retrieve(
        self, request: DRFRequest, object: Product, **kwargs: Any
    ) -> DRFResponse:
        """One product with its stock and reservations."""
        return DRFResponse(ProductSerializer(object).data)

    @extend_schema(
        summary="Create product",
        description="Creates a product card without stock. "
        "Stock is added with POST /products/{id}/stock/.",
        request=ProductCreateSerializer,
        responses={
            201: ProductSerializer,
            400: OpenApiResponse(description="Validation errors by field."),
        },
    )
    @validate_serializer_data(ProductCreateSerializer)
    def create(
        self,
        request: DRFRequest,
        validated_data: dict[str, Any],
        **kwargs: Any,
    ) -> DRFResponse:
        """Creates a product and writes it to the history."""
        product: Product = validated_data["product"]
        try:
            with transaction.atomic():
                product.save()
                History.objects.log(
                    HistoryEvent.PRODUCT_CREATED,
                    request.user,
                    product,
                )
        except IntegrityError:
            return DRFResponse(
                {"sku": [self.SKU_TAKEN_MSG]},
                status=HTTP_400_BAD_REQUEST,
            )

        product = with_stock(Product.objects.filter(pk=product.pk)).get()
        return DRFResponse(
            ProductSerializer(product).data,
            status=HTTP_201_CREATED,
        )

    @extend_schema(
        summary="Receive product to a warehouse",
        description="Adds quantity to the stock (creates the stock row "
        "if the product was not in this warehouse) and writes a receipt "
        "movement.",
        request=StockReceiptSerializer,
        responses={
            201: ProductStockSerializer,
            400: OpenApiResponse(description="Validation errors by field."),
            404: OpenApiResponse(description="Product not found."),
        },
    )
    @action(
        detail=True,
        methods=["post"],
        url_path="stock",
        # SPEC: receipts are made by the warehouse manager
        permission_classes=(IsWarehouseManager,),
    )
    @find_object(visible_products, PRODUCT_NOT_FOUND_MSG)
    @validate_serializer_data(StockReceiptSerializer)
    def add_stock(
        self,
        request: DRFRequest,
        object: Product,
        validated_data: dict[str, Any],
        **kwargs: Any,
    ) -> DRFResponse:
        """Receipt: movement, stock and history change together."""
        movement: StockMovement = validated_data["movement"]

        with transaction.atomic():
            movement.save()
            History.objects.log(
                HistoryEvent.STOCK_RECEIVED,
                request.user,
                object,
                comment=movement.comment,
                details={
                    "movement_id": movement.id,
                    "warehouse_id": movement.warehouse_id,
                    "warehouse_name": movement.warehouse.name,
                    "quantity": movement.quantity,
                },
            )

        stock = Stock.objects.select_related("warehouse").get(
            product=object, warehouse=movement.warehouse
        )
        return DRFResponse(
            ProductStockSerializer(stock).data, status=HTTP_201_CREATED
        )
