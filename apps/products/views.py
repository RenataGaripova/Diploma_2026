# Python modules
from typing import Any, Optional

# Django + DRF modules
from django.db.models import (
    Exists,
    OuterRef,
    Q,
)
from drf_spectacular.utils import (
    OpenApiParameter,
    OpenApiResponse,
    extend_schema,
)
from django.utils.translation import gettext_lazy as _
from rest_framework.exceptions import NotFound
from rest_framework.request import Request as DRFRequest
from rest_framework.response import Response as DRFResponse
from rest_framework.status import HTTP_404_NOT_FOUND
from rest_framework.viewsets import ViewSet

# Project modules
from apps.abstracts.decorators import find_object, validate_serializer_data
from apps.abstracts.helpers import error_response
from apps.abstracts.pagination import ProductPagination
from apps.companies.models import Warehouse
from apps.inventory.models import Stock
from apps.products.helpers import (
    active_reservations,
    visible_products,
    visible_products_with_stock,
    with_stock,
)
from apps.products.models import Product
from apps.products.serializers import (
    ProductListQuerySerializer,
    ProductPageSerializer,
    ProductSerializer,
)


class ProductViewSet(ViewSet):
    """ViewSet handling requests to Product's table."""

    PRODUCT_NOT_FOUND_MSG = _("Product not found.")

    # numeric ids only; queryset tells drf-spectacular that {id} is int
    lookup_value_regex = r"\d+"
    queryset = Product.objects.none()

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
