# Django modules
from django.contrib import admin

# Project modules
from apps.abstracts.admin import ReadOnlyAdminMixin
from apps.history.admin import HistoryInline

from .models import Reservation


@admin.register(Reservation)
class ReservationAdmin(ReadOnlyAdminMixin, admin.ModelAdmin):
    """Admin configuration for Reservation model."""

    list_display = (
        "id",
        "product",
        "quantity",
        "source_warehouse",
        "destination_warehouse",
        "status",
        "delivery_status",
        "requested_by",
        "created_at",
    )
    list_filter = ("status", "delivery_status", "company")
    list_select_related = (
        "product",
        "source_warehouse",
        "destination_warehouse",
        "requested_by",
    )
    search_fields = ("product__name", "product__sku", "comment")
    date_hierarchy = "created_at"
    inlines = (HistoryInline,)
