# Python modules
from typing import Any

# Django modules
from django.http import HttpRequest


class ReadOnlyAdminMixin:
    """
    Makes a model view-only in the admin.

    Used for data that must change only through business operations
    (stock balances, movement journal, reservations), otherwise editing
    in the admin would break stock consistency.
    """

    def has_add_permission(self, request: HttpRequest, obj: Any = None) -> bool:
        """Forbids adding objects."""
        return False

    def has_change_permission(self, request: HttpRequest, obj: Any = None) -> bool:
        """Forbids changing objects."""
        return False

    def has_delete_permission(self, request: HttpRequest, obj: Any = None) -> bool:
        """Forbids deleting objects."""
        return False
