# Django + DRF modules
from django.db.models import (
    BooleanField,
    Case,
    F,
    Q,
    QuerySet,
    Value,
    When,
)
from rest_framework.request import Request as DRFRequest

# Project modules
from apps.inventory.models import Stock, StockMovement
from apps.users.models import CustomUser

Role = CustomUser.Role


def company_stock(request: DRFRequest) -> QuerySet[Stock]:
    """
    Stock rows of the user's company in active warehouses and of active
    products, with available quantity and the low-stock flag.
    """
    return (
        Stock.objects
        .filter(
            company_id=request.user.company_id,
            warehouse__is_active=True,
            product__is_active=True,
            product__deleted_at__isnull=True,
        )
        .select_related("product", "warehouse")
        .annotate(
            available=F("quantity") - F("reserved_quantity"),
            is_low=Case(
                When(
                    Q(min_quantity__isnull=False)
                    & Q(min_quantity__gte=F("quantity") - F("reserved_quantity")),
                    then=Value(True),
                ),
                default=Value(False),
                output_field=BooleanField(),
            ),
        )
    )


def visible_movements(request: DRFRequest) -> QuerySet[StockMovement]:
    """Journal: manager — his warehouse; admin — the whole company."""
    user: CustomUser = request.user
    movements = StockMovement.objects.filter(
        company_id=user.company_id
    ).select_related("product", "warehouse", "created_by")
    if user.role == Role.WAREHOUSE_MANAGER:
        return movements.filter(warehouse_id=user.warehouse_id)
    if user.role == Role.ADMIN:
        return movements
    return movements.none()
