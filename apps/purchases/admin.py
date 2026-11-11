# Django modules
from django.contrib import admin

# Project modules
from apps.history.admin import HistoryInline

from .models import PurchaseRequest


@admin.register(PurchaseRequest)
class PurchaseRequestAdmin(admin.ModelAdmin):
    """Admin configuration for PurchaseRequest model."""

    list_display = (
        "id",
        "product",
        "product_name",
        "quantity",
        "destination_warehouse",
        "status",
        "requested_by",
        "created_at",
    )
    list_filter = ("status", "company")
    list_select_related = ("product", "destination_warehouse", "requested_by")
    search_fields = ("product__name", "product__sku", "product_name", "comment")
    date_hierarchy = "created_at"
    # status changes go through the API so that history and
    # notifications are written
    readonly_fields = (
        "status",
        "reviewed_by",
        "reviewed_at",
        "created_at",
        "updated_at",
    )
    inlines = (HistoryInline,)
