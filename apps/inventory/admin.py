# Python modules
from decimal import Decimal

# Django modules
from django.contrib import admin
from django.utils.translation import gettext_lazy as _

# Project modules
from apps.abstracts.admin import ReadOnlyAdminMixin

from .models import Stock, StockMovement


@admin.register(Stock)
class StockAdmin(ReadOnlyAdminMixin, admin.ModelAdmin):
    """Admin configuration for Stock model."""

    list_display = (
        "product",
        "warehouse",
        "quantity",
        "reserved_quantity",
        "available_quantity",
        "company",
    )
    list_filter = ("company", "warehouse")
    list_select_related = ("product", "warehouse", "company")
    search_fields = ("product__name", "product__sku")

    @admin.display(description=_("Available"))
    def available_quantity(self, obj: Stock) -> Decimal:
        """Returns quantity available for reservation."""
        return obj.available_quantity


@admin.register(StockMovement)
class StockMovementAdmin(ReadOnlyAdminMixin, admin.ModelAdmin):
    """Admin configuration for StockMovement model."""

    list_display = (
        "created_at",
        "product",
        "warehouse",
        "type",
        "quantity",
        "created_by",
        "company",
    )
    list_filter = ("type", "company", "warehouse")
    list_select_related = ("product", "warehouse", "created_by", "company")
    search_fields = ("product__name", "product__sku", "comment")
    date_hierarchy = "created_at"
