# Django modules
from django.contrib import admin

# Project modules
from .models import Notification


@admin.register(Notification)
class NotificationAdmin(admin.ModelAdmin):
    """Admin configuration for Notification model."""

    list_display = ("type", "user", "is_read", "company", "created_at")
    list_filter = ("type", "is_read", "company")
    list_select_related = ("user", "company")
    search_fields = ("message", "user__phone", "user__last_name")
    readonly_fields = ("created_at", "updated_at")
