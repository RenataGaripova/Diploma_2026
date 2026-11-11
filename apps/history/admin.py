# Django modules
from django.contrib import admin

# Project modules
from apps.abstracts.admin import ReadOnlyAdminMixin

from .models import History


class HistoryInline(ReadOnlyAdminMixin, admin.TabularInline):
    """Inline history of an object."""

    model = History
    extra = 0
    fields = ("created_at", "event", "user", "comment", "details")
    readonly_fields = fields
    ordering = ("created_at",)


@admin.register(History)
class HistoryAdmin(ReadOnlyAdminMixin, admin.ModelAdmin):
    """Admin configuration for History model."""

    list_display = ("created_at", "event", "user", "company")
    list_filter = ("event", "company")
    list_select_related = ("user", "company")
    search_fields = ("comment", "user__phone", "user__last_name")
    date_hierarchy = "created_at"
