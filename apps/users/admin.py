# Django modules
from django.contrib import admin
from django.contrib.auth.admin import UserAdmin
from django.contrib.auth.forms import UserChangeForm, UserCreationForm
from django.utils.translation import gettext_lazy as _

# Project modules
from .models import CustomUser


class CustomUserCreationForm(UserCreationForm):
    """Add form: password is entered twice, validated and hashed."""

    class Meta:
        """Meta options for CustomUserCreationForm."""

        model = CustomUser
        fields = (
            "phone",
            "first_name",
            "last_name",
            "role",
            "company",
            "warehouse",
        )


class CustomUserChangeForm(UserChangeForm):
    """Change form: password is shown as a hash with a link to the change page."""

    class Meta:
        """Meta options for CustomUserChangeForm."""

        model = CustomUser
        fields = "__all__"


@admin.register(CustomUser)
class CustomUserAdmin(UserAdmin):
    """Admin configuration for CustomUser model."""

    add_form = CustomUserCreationForm
    form = CustomUserChangeForm

    list_display = (
        "phone",
        "last_name",
        "first_name",
        "role",
        "company",
        "warehouse",
        "is_active",
    )
    list_filter = ("role", "is_active", "is_staff", "company")
    list_select_related = ("company", "warehouse")
    search_fields = ("phone", "email", "first_name", "last_name", "job_title")
    # UserAdmin sorts by username, which CustomUser does not have
    ordering = ("-created_at",)
    readonly_fields = ("created_at", "updated_at", "last_login", "created_by")

    fieldsets = (
        (None, {"fields": ("phone", "password")}),
        (
            _("Personal info"),
            {"fields": ("last_name", "first_name", "email", "job_title")},
        ),
        (_("Work"), {"fields": ("role", "company", "warehouse")}),
        (
            _("Access"),
            {
                "fields": (
                    "is_active",
                    "is_staff",
                    "is_superuser",
                    "groups",
                    "user_permissions",
                )
            },
        ),
        (
            _("Service info"),
            {"fields": ("created_by", "last_login", "created_at", "updated_at")},
        ),
    )
    add_fieldsets = (
        (
            None,
            {"classes": ("wide",), "fields": ("phone", "password1", "password2")},
        ),
        (_("Personal info"), {"fields": ("last_name", "first_name")}),
        (_("Work"), {"fields": ("role", "company", "warehouse")}),
    )

    def save_model(self, request, obj, form, change) -> None:
        """Remembers who created the user."""
        if not change:
            obj.created_by = request.user
        super().save_model(request, obj, form, change)
