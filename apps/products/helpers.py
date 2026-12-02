# Python modules
from decimal import Decimal
from typing import Optional

# Django + DRF modules
from django.db.models import (
    DecimalField,
    F,
    Prefetch,
    Q,
    QuerySet,
    Sum,
    Value,
)
from django.db.models.functions import Coalesce
from rest_framework.request import Request as DRFRequest

# Project modules
from apps.abstracts.models import QUANTITY_DECIMAL_PLACES, QUANTITY_MAX_DIGITS
from apps.abstracts.choices import DeliveryStatus, ReservationStatus
from apps.companies.models import Warehouse
from apps.inventory.models import Stock
from apps.products.models import Product
from apps.reservations.models import Reservation
from apps.users.models import CustomUser

Role = CustomUser.Role

# roles that also see deactivated products
ROLES_SEEING_INACTIVE = (Role.PLATFORM_ADMIN, Role.ADMIN)

# requests that are not closed: waiting for review or holding stock
ACTIVE_RESERVATION_STATUSES = (
    ReservationStatus.PENDING,
    ReservationStatus.APPROVED,
)


def visible_products(request: DRFRequest) -> QuerySet[Product]:
    """Returns visible products based on user's role."""
    user: CustomUser = request.user
    products: QuerySet[Product] = Product.objects.all()

    if user.role != Role.PLATFORM_ADMIN:
        products = products.filter(company_id=user.company_id)
    if user.role not in ROLES_SEEING_INACTIVE:
        products = products.filter(is_active=True)
    return products


def active_reservations(
    warehouse: Optional[Warehouse] = None,
) -> QuerySet[Reservation]:
    """Returns a list of pending and approved reservations."""

    reservations: QuerySet[Reservation] = Reservation.objects.filter(
        status__in=ACTIVE_RESERVATION_STATUSES
    )
    if warehouse is not None:
        reservations = reservations.filter(
            Q(
                delivery_status=DeliveryStatus.DELIVERED,
                destination_warehouse=warehouse,
            )
            | (
                Q(source_warehouse=warehouse)
                & ~Q(
                    delivery_status__in=(
                        DeliveryStatus.DELIVERED,
                        DeliveryStatus.IN_TRANSIT,
                    )
                )
            )
        )
    return reservations


def with_stock(
    products: QuerySet[Product],
    warehouse: Optional[Warehouse] = None,
) -> QuerySet[Product]:
    """Adds stock totals, the list of stocks and active reservations to every product."""

    in_scope = Q(stocks__warehouse__is_active=True)
    stocks: QuerySet[Stock] = (
        Stock.objects
        .filter(warehouse__is_active=True, quantity__gt=0)
        .select_related("warehouse")
        .order_by("warehouse__city", "warehouse__name")
    )
    if warehouse is not None:
        in_scope &= Q(stocks__warehouse=warehouse)
        stocks = stocks.filter(warehouse=warehouse)

    reservations = (
        active_reservations(warehouse)
        .select_related("requested_by")
        .order_by("created_at")
    )

    zero = Value(
        Decimal("0"),
        output_field=DecimalField(
            max_digits=QUANTITY_MAX_DIGITS,
            decimal_places=QUANTITY_DECIMAL_PLACES,
        ),
    )
    return (
        products
        .select_related("category")
        .annotate(
            total_quantity=Coalesce(
                Sum("stocks__quantity", filter=in_scope), zero
            ),
            total_reserved=Coalesce(
                Sum("stocks__reserved_quantity", filter=in_scope), zero
            ),
        )
        .annotate(total_available=F("total_quantity") - F("total_reserved"))
        .prefetch_related(
            Prefetch("stocks", queryset=stocks, to_attr="visible_stocks"),
            Prefetch(
                "reservations",
                queryset=reservations,
                to_attr="active_reservations",
            ),
        )
    )


def visible_products_with_stock(request: DRFRequest) -> QuerySet[Product]:
    """Source for find_object: visible products with all their stock."""
    return with_stock(visible_products(request))
