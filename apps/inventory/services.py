"""Stock operations of the warehouse manager. Stock changes only via the journal."""

# Python modules
from decimal import Decimal
from typing import Optional

# Django modules
from django.db import transaction
from django.utils.translation import gettext_lazy as _

# Project modules
from apps.abstracts.choices import HistoryEvent, StockMovementType
from apps.abstracts.helpers import BusinessRuleError
from apps.history.models import History
from apps.inventory.models import Stock, StockMovement
from apps.notifications.services import format_quantity
from apps.products.models import Product
from apps.users.models import CustomUser


def _locked_stock(user: CustomUser, product: Product) -> Stock:
    """Stock row of the product in the manager's warehouse, locked."""
    return Stock.objects.get_locked(
        company_id=user.company_id,
        product_id=product.pk,
        warehouse_id=user.warehouse_id,
    )


def _log(
    event: str,
    user: CustomUser,
    product: Product,
    comment: str,
    **details: object,
) -> None:
    History.objects.log(
        event, user, product, comment=comment,
        details={"warehouse_id": user.warehouse_id, **details},
    )


def adjust(
    user: CustomUser, product: Product, counted: Decimal, comment: str
) -> StockMovement:
    """
    Manual correction after a count: the physical quantity becomes
    `counted`. It can not go below what is reserved.
    """
    with transaction.atomic():
        stock = _locked_stock(user, product)
        if counted < stock.reserved_quantity:
            raise BusinessRuleError(
                _("%(reserved)s %(unit)s of this product are reserved: the "
                  "quantity can not be lower. Release the reservations "
                  "first.") % {
                    "reserved": format_quantity(stock.reserved_quantity),
                    "unit": product.get_unit_display(),
                }
            )
        delta = counted - stock.quantity
        if delta == 0:
            raise BusinessRuleError(_("The quantity did not change."))
        movement = StockMovement(
            company_id=user.company_id,
            product=product,
            warehouse_id=user.warehouse_id,
            type=StockMovementType.ADJUSTMENT,
            quantity=delta,
            comment=comment,
            created_by=user,
        )
        movement.save()
        _log(HistoryEvent.STOCK_ADJUSTED, user, product, comment,
             movement_id=movement.pk, quantity=delta, counted=counted)
    return movement


def write_off_defect(
    user: CustomUser, product: Product, quantity: Decimal, comment: str
) -> StockMovement:
    """Defective goods leave the warehouse; only available stock."""
    with transaction.atomic():
        stock = _locked_stock(user, product)
        if stock.available_quantity < quantity:
            raise BusinessRuleError(
                _("Only %(available)s %(unit)s are available for "
                  "write-off.") % {
                    "available": format_quantity(stock.available_quantity),
                    "unit": product.get_unit_display(),
                }
            )
        movement = StockMovement(
            company_id=user.company_id,
            product=product,
            warehouse_id=user.warehouse_id,
            type=StockMovementType.WRITE_OFF,
            quantity=-quantity,
            comment=comment,
            created_by=user,
        )
        movement.save()
        _log(HistoryEvent.STOCK_WRITTEN_OFF, user, product, comment,
             movement_id=movement.pk, quantity=-quantity)
    return movement


def set_min_quantity(
    user: CustomUser, product: Product, min_quantity: Optional[Decimal]
) -> Stock:
    """Low-stock level of the product in the manager's warehouse."""
    with transaction.atomic():
        stock = _locked_stock(user, product)
        stock.min_quantity = min_quantity
        stock.save(update_fields=("min_quantity", "updated_at"))
        _log(HistoryEvent.STOCK_MIN_CHANGED, user, product, "",
             min_quantity=min_quantity)
    return stock
