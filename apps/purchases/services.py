"""Purchase requests: the seller asks, admins and managers move the status."""

# Python modules
from decimal import Decimal
from typing import Optional

# Django modules
from django.db import transaction
from django.utils import timezone
from django.utils.translation import gettext_lazy as _
from rest_framework.status import HTTP_403_FORBIDDEN, HTTP_409_CONFLICT

# Project modules
from apps.abstracts.choices import (
    HistoryEvent,
    NotificationType,
    PurchaseStatus,
)
from apps.abstracts.helpers import BusinessRuleError
from apps.history.models import History
from apps.notifications.services import (
    company_admins,
    format_quantity,
    notify,
    render,
    warehouse_managers,
)
from apps.products.models import Product
from apps.purchases.models import PurchaseRequest
from apps.users.models import CustomUser

Role = CustomUser.Role

STATUS_EVENTS = {
    PurchaseStatus.APPROVED: HistoryEvent.PURCHASE_APPROVED,
    PurchaseStatus.REJECTED: HistoryEvent.PURCHASE_REJECTED,
    PurchaseStatus.ORDERED: HistoryEvent.PURCHASE_ORDERED,
    PurchaseStatus.RECEIVED: HistoryEvent.PURCHASE_RECEIVED,
    PurchaseStatus.CANCELLED: HistoryEvent.PURCHASE_CANCELLED,
}


def _label(purchase: PurchaseRequest) -> dict[str, str]:
    return {
        "id": str(purchase.pk),
        "product": purchase.display_name,
        "quantity": format_quantity(purchase.quantity),
        "warehouse": str(purchase.destination_warehouse),
        "status": str(purchase.get_status_display()),
    }


def create_purchase(
    user: CustomUser,
    quantity: Decimal,
    product: Optional[Product] = None,
    product_name: str = "",
    comment: str = "",
) -> PurchaseRequest:
    """Seller asks to buy goods for his own warehouse."""
    with transaction.atomic():
        purchase = PurchaseRequest(
            company_id=user.company_id,
            product=product,
            product_name="" if product else product_name,
            destination_warehouse_id=user.warehouse_id,
            quantity=quantity,
            comment=comment,
            requested_by=user,
        )
        purchase.full_clean()
        purchase.save()
        History.objects.log(
            HistoryEvent.PURCHASE_CREATED, user, purchase, comment=comment
        )
        notify(
            list(company_admins(user.company_id))
            + list(warehouse_managers(user.warehouse_id)),
            NotificationType.PURCHASE_NEW,
            render(
                _("New purchase request #%(id)s: %(product)s, %(quantity)s "
                  "for %(warehouse)s."),
                **_label(purchase),
            ),
            purchase_request=purchase,
        )
    return purchase


def can_manage(user: CustomUser, purchase: PurchaseRequest) -> bool:
    """Admin: any request; manager: requests to his warehouse."""
    if user.company_id != purchase.company_id:
        return False
    return user.role == Role.ADMIN or (
        user.role == Role.WAREHOUSE_MANAGER
        and user.warehouse_id == purchase.destination_warehouse_id
    )


def change_status(
    purchase_id: int, user: CustomUser, status: str, comment: str = ""
) -> PurchaseRequest:
    """Moves the request along pending → approved → ordered → received."""
    with transaction.atomic():
        purchase = (
            PurchaseRequest.objects
            .select_for_update(of=("self",))
            .select_related("product", "destination_warehouse")
            .get(pk=purchase_id, company_id=user.company_id)
        )
        if not can_manage(user, purchase):
            raise BusinessRuleError(
                _("This request belongs to another warehouse."),
                HTTP_403_FORBIDDEN,
            )
        if not purchase.can_change_status_to(status):
            raise BusinessRuleError(
                _("The status can not change from \"%(current)s\" to "
                  "\"%(new)s\".") % {
                    "current": purchase.get_status_display(),
                    "new": PurchaseStatus(status).label,
                },
                HTTP_409_CONFLICT,
            )
        purchase.status = status
        if status in (PurchaseStatus.APPROVED, PurchaseStatus.REJECTED):
            purchase.reviewed_by = user
            purchase.reviewed_at = timezone.now()
            purchase.review_comment = comment
        purchase.save()
        History.objects.log(
            STATUS_EVENTS[status], user, purchase, comment=comment
        )
        label = _label(purchase)
        message = render(
            _("Purchase request #%(id)s (%(product)s, %(quantity)s): "
              "%(status)s."),
            **label,
        )
        if comment:
            message = f"{message} {comment}"
        notify(
            [purchase.requested_by],
            NotificationType.PURCHASE_STATUS,
            message,
            purchase_request=purchase,
        )
    return purchase
