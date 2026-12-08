# Python modules
from decimal import Decimal
from typing import Iterable, Optional

# Django modules
from django.conf import settings
from django.db.models import QuerySet
from django.utils import translation

# Project modules
from apps.notifications.models import Notification
from apps.users.models import CustomUser

Role = CustomUser.Role


def format_quantity(quantity: Decimal) -> str:
    """120.000 -> "120", 2.500 -> "2.5"."""
    text = f"{Decimal(quantity).normalize():f}"
    return text


def warehouse_managers(warehouse_id: int) -> QuerySet[CustomUser]:
    """Active managers of the warehouse."""
    return CustomUser.objects.filter(
        warehouse_id=warehouse_id,
        role=Role.WAREHOUSE_MANAGER,
        is_active=True,
    )


def company_admins(company_id: int) -> QuerySet[CustomUser]:
    """Active admins of the company."""
    return CustomUser.objects.filter(
        company_id=company_id, role=Role.ADMIN, is_active=True
    )


def render(template: str, **params: object) -> str:
    """
    Renders a lazy translated template in the language of notifications
    (Russian, the language of the interface), not in the language of the
    request that caused the notification.
    """
    with translation.override(settings.NOTIFICATIONS_LANGUAGE):
        return str(template) % params if params else str(template)


def notify(
    users: Iterable[CustomUser],
    type: str,
    message: str,
    reservation: Optional[object] = None,
    purchase_request: Optional[object] = None,
    exclude: Optional[CustomUser] = None,
) -> list[Notification]:
    """Creates one in-app notification per recipient (message from render())."""
    target = reservation or purchase_request
    notifications = [
        Notification(
            company_id=target.company_id,
            user=user,
            type=type,
            reservation=reservation,
            purchase_request=purchase_request,
            message=message,
        )
        for user in {user.pk: user for user in users}.values()
        if exclude is None or user.pk != exclude.pk
    ]
    return Notification.objects.bulk_create(notifications)
