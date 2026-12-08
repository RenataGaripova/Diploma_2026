# Python modules
from decimal import Decimal
from typing import Any

# Django modules
from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import (
    PROTECT,
    CharField,
    CheckConstraint,
    DateTimeField,
    DecimalField,
    F,
    ForeignKey,
    Index,
    Manager,
    Model,
    Q,
    TextField,
    UniqueConstraint,
)
from django.utils.translation import gettext_lazy as _

# Project modules
from apps.abstracts.models import (
    QUANTITY_DECIMAL_PLACES,
    QUANTITY_MAX_DIGITS,
    AbstractBaseModel,
    CompanyScopedMixin,
)
from apps.abstracts.choices import StockMovementType


class StockManager(Manager):
    """Manager for Stock model."""

    def get_locked(
        self, company_id: int, product_id: int, warehouse_id: int
    ) -> "Stock":
        """Returns the stock row locked for update, creates it if missing."""
        stock, _created = self.select_for_update().get_or_create(
            product_id=product_id,
            warehouse_id=warehouse_id,
            defaults={"company_id": company_id},
        )
        return stock


class Stock(CompanyScopedMixin, AbstractBaseModel):
    """Stock balance of a product in a warehouse."""

    COMPANY_SCOPED_FIELDS = ("product", "warehouse")

    company = ForeignKey(
        "companies.Company",
        on_delete=PROTECT,
        related_name="stocks",
        verbose_name=_("Company"),
    )
    product = ForeignKey(
        "products.Product",
        on_delete=PROTECT,
        related_name="stocks",
        verbose_name=_("Product"),
    )
    warehouse = ForeignKey(
        "companies.Warehouse",
        on_delete=PROTECT,
        related_name="stocks",
        verbose_name=_("Warehouse"),
    )
    # physically in the warehouse
    quantity = DecimalField(
        max_digits=QUANTITY_MAX_DIGITS,
        decimal_places=QUANTITY_DECIMAL_PLACES,
        default=Decimal("0"),
        verbose_name=_("Quantity"),
    )
    # part of quantity held by approved reservations
    reserved_quantity = DecimalField(
        max_digits=QUANTITY_MAX_DIGITS,
        decimal_places=QUANTITY_DECIMAL_PLACES,
        default=Decimal("0"),
        verbose_name=_("Reserved quantity"),
    )

    # low-stock level set by the manager; empty: no level
    min_quantity = DecimalField(
        max_digits=QUANTITY_MAX_DIGITS,
        decimal_places=QUANTITY_DECIMAL_PLACES,
        null=True,
        blank=True,
        verbose_name=_("Minimum quantity"),
    )

    objects = StockManager()

    class Meta:
        """Meta options."""

        verbose_name = _("Stock balance")
        verbose_name_plural = _("Stock balances")
        ordering = ["-updated_at"]
        constraints = [
            UniqueConstraint(
                fields=["product", "warehouse"],
                name="uq_stock_product_warehouse",
            ),
            CheckConstraint(
                condition=Q(quantity__gte=0),
                name="chk_stock_quantity_non_negative",
            ),
            CheckConstraint(
                condition=Q(reserved_quantity__gte=0),
                name="chk_stock_reserved_non_negative",
            ),
            CheckConstraint(
                condition=Q(reserved_quantity__lte=F("quantity")),
                name="chk_stock_reserved_le_quantity",
            ),
            CheckConstraint(
                condition=Q(min_quantity__isnull=True)
                | Q(min_quantity__gte=0),
                name="chk_stock_min_quantity_non_negative",
            ),
        ]

    def __str__(self):
        """Returns string representation of an object"""
        return f"{self.product} — {self.warehouse}"

    # quantity - reserved_quantity
    @property
    def available_quantity(self) -> Decimal:
        """Returns quantity that can be reserved or written off."""
        return self.quantity - self.reserved_quantity

    def change(
        self,
        quantity_delta: Decimal = Decimal("0"),
        reserved_delta: Decimal = Decimal("0"),
    ) -> None:
        """
        Changes the balance and saves it.

        Values are written absolutely, so the row must be locked in the
        current transaction (StockManager.get_locked), or a parallel change
        would be lost.
        """
        if not transaction.get_connection().in_atomic_block:
            raise RuntimeError("Stock.change() must run inside a transaction")
        quantity = self.quantity + quantity_delta
        reserved = self.reserved_quantity + reserved_delta
        if quantity < 0:
            raise ValidationError(
                _("Not enough stock in the warehouse"),
                code="not_enough_stock",
            )
        if reserved < 0:
            raise ValidationError(
                _("Reserved quantity can not become negative"),
                code="negative_reserve",
            )
        if reserved > quantity:
            raise ValidationError(
                _("Not enough available stock"),
                code="not_enough_available",
            )

        self.quantity = quantity
        self.reserved_quantity = reserved
        self.save(
            update_fields=["quantity", "reserved_quantity", "updated_at"]
        )


class StockMovement(CompanyScopedMixin, Model):
    """Journal of stock changes: who, when and what changed."""

    MAX_TYPE_LENGTH = 32
    COMPANY_SCOPED_FIELDS = (
        "product",
        "warehouse",
        "reservation",
        "created_by",
    )

    company = ForeignKey(
        "companies.Company",
        on_delete=PROTECT,
        related_name="stock_movements",
        verbose_name=_("Company"),
    )
    product = ForeignKey(
        "products.Product",
        on_delete=PROTECT,
        related_name="stock_movements",
        verbose_name=_("Product"),
    )
    warehouse = ForeignKey(
        "companies.Warehouse",
        on_delete=PROTECT,
        related_name="stock_movements",
        verbose_name=_("Warehouse"),
    )
    type = CharField(
        max_length=MAX_TYPE_LENGTH,
        choices=StockMovementType.choices,
        verbose_name=_("Operation type"),
    )
    # signed: + incoming, - outgoing
    quantity = DecimalField(
        max_digits=QUANTITY_MAX_DIGITS,
        decimal_places=QUANTITY_DECIMAL_PLACES,
        verbose_name=_("Quantity change"),
    )
    reservation = ForeignKey(
        "reservations.Reservation",
        on_delete=PROTECT,
        null=True,
        blank=True,
        related_name="stock_movements",
        verbose_name=_("Reservation"),
    )
    comment = TextField(blank=True, verbose_name=_("Comment"))
    created_by = ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=PROTECT,
        related_name="stock_movements",
        verbose_name=_("Created by"),
    )
    created_at = DateTimeField(auto_now_add=True, verbose_name=_("Created at"))

    class Meta:
        """Meta options."""

        verbose_name = _("Stock movement")
        verbose_name_plural = _("Stock movements")
        ordering = ["-created_at"]
        indexes = [
            Index(fields=["product", "warehouse", "-created_at"]),
            Index(fields=["company", "-created_at"]),
        ]
        constraints = [
            CheckConstraint(
                condition=(
                    Q(type__in=["receipt", "transfer_in"], quantity__gt=0)
                    | Q(
                        type__in=[
                            "write_off",
                            "reservation_write_off",
                            "transfer_out",
                        ],
                        quantity__lt=0,
                    )
                    | (Q(type="adjustment") & ~Q(quantity=0))
                ),
                name="chk_movement_quantity_sign",
            ),
            CheckConstraint(
                condition=(
                    Q(type="reservation_write_off", reservation__isnull=False)
                    | Q(type__in=["transfer_out", "transfer_in"])
                    | Q(
                        type__in=["receipt", "adjustment", "write_off"],
                        reservation__isnull=True,
                    )
                ),
                name="chk_movement_reservation",
            ),
        ]

    def __str__(self):
        """Returns string representation of an object"""
        return f"{self.get_type_display()} {self.quantity:+} — {self.product}"

    def save(self, *args: Any, **kwargs: Any) -> None:
        """Saves a new movement and applies it to the stock balance."""
        if not self._state.adding:
            raise ValueError(_("Stock movements can not be changed"))

        with transaction.atomic():
            stock = Stock.objects.get_locked(
                company_id=self.company_id,
                product_id=self.product_id,
                warehouse_id=self.warehouse_id,
            )
            stock.change(
                quantity_delta=self.quantity,
                reserved_delta=(
                    self.quantity if self.reservation_id else Decimal("0")
                ),
            )
            super().save(*args, **kwargs)

    def delete(self, *args: Any, **kwargs: Any) -> None:
        """Movements are never deleted: fix mistakes with an adjustment."""
        raise ValueError(_("Stock movements can not be deleted"))
