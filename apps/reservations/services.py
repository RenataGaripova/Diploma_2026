"""
Business operations with reservations and inter-warehouse transfers.

Every operation runs in one transaction and locks the reservation row first,
then the stock row (always in this order, so two operations never wait for
each other in a circle). The status is checked again after the lock: a
request that another employee has just processed gives a 409.

Stock arithmetic (see Stock.change and StockMovement.save):
- approve:   reserved += q at the source warehouse
- ship:      transfer_out  quantity -= q, reserved -= q at the source
- receive:   transfer_in   quantity += q, reserved += q at the destination
- release:   reserved -= q where the goods are now
- write off: reservation_write_off quantity -= q, reserved -= q there
"""

# Python modules
from datetime import datetime
from decimal import Decimal
from typing import Optional

# Django modules
from django.conf import settings
from django.core.cache import cache
from django.db import transaction
from django.utils import timezone
from django.utils.translation import gettext_lazy as _
from rest_framework.status import HTTP_403_FORBIDDEN, HTTP_409_CONFLICT

# Project modules
from apps.abstracts.choices import (
    DeliveryStatus,
    HistoryEvent,
    NotificationType,
    ReservationStatus,
    StockMovementType,
)
from apps.abstracts.helpers import BusinessRuleError
from apps.companies.models import Warehouse
from apps.history.models import History
from apps.inventory.models import Stock, StockMovement
from apps.notifications.services import (
    format_quantity,
    notify,
    render,
    warehouse_managers,
)
from apps.products.models import Product
from apps.reservations.models import Reservation
from apps.users.models import CustomUser

Role = CustomUser.Role

ALREADY_PROCESSED = _(
    "The request has already been processed by another employee. "
    "Refresh the page."
)
NOT_YOUR_WAREHOUSE = _("This operation belongs to another warehouse.")
NOT_APPROVED = _("The reservation is not approved yet.")
NOT_SHIPPED = _("The goods have not been shipped yet.")
ALREADY_SHIPPED = _("The goods have already been shipped.")
ALREADY_DELIVERED = _("The goods have already been received.")
NO_DELIVERY = _("This reservation needs no delivery.")


def _delivery_error(reservation: Reservation, wanted: str) -> BusinessRuleError:
    """Why the delivery step can not happen now, in plain words."""
    if reservation.status != ReservationStatus.APPROVED:
        message = (
            NOT_APPROVED if reservation.status == ReservationStatus.PENDING
            else ALREADY_PROCESSED
        )
    elif reservation.delivery_status == DeliveryStatus.NOT_NEEDED:
        message = NO_DELIVERY
    elif wanted == DeliveryStatus.DELIVERED and (
        reservation.delivery_status == DeliveryStatus.PENDING
    ):
        message = NOT_SHIPPED
    elif reservation.delivery_status == DeliveryStatus.DELIVERED:
        message = ALREADY_DELIVERED
    else:
        message = ALREADY_SHIPPED
    return BusinessRuleError(message, HTTP_409_CONFLICT)


def _locked(reservation_id: int, company_id: int) -> Reservation:
    """Returns the reservation locked for update (404 is checked by the view)."""
    return (
        Reservation.objects
        .select_for_update(of=("self",))
        .select_related("product", "source_warehouse", "destination_warehouse")
        .get(pk=reservation_id, company_id=company_id)
    )


def _require_manager_of(user: CustomUser, warehouse_id: Optional[int]) -> None:
    """Only a manager of the given warehouse may continue."""
    if not (
        user.role == Role.WAREHOUSE_MANAGER
        and warehouse_id is not None
        and user.warehouse_id == warehouse_id
    ):
        raise BusinessRuleError(NOT_YOUR_WAREHOUSE, HTTP_403_FORBIDDEN)


def _label(reservation: Reservation) -> dict[str, str]:
    """Parameters for notification texts."""
    return {
        "id": str(reservation.pk),
        "product": reservation.product.name,
        "quantity": format_quantity(reservation.quantity),
        "unit": reservation.product.get_unit_display(),
        "source": str(reservation.source_warehouse),
        "destination": str(reservation.destination_warehouse),
    }


# Create


def create_reservation(
    user: CustomUser,
    product: Product,
    source_warehouse: Warehouse,
    quantity: Decimal,
    comment: str = "",
) -> Reservation:
    """
    Seller asks to reserve goods in his own or another city's warehouse.
    The goods are needed in the seller's own warehouse (destination).
    """
    if not product.is_active:
        raise BusinessRuleError(_("Product is deactivated"))
    if not source_warehouse.is_active:
        raise BusinessRuleError(_("Warehouse is deactivated"))

    with transaction.atomic():
        reservation = Reservation(
            company_id=user.company_id,
            product=product,
            source_warehouse=source_warehouse,
            destination_warehouse_id=user.warehouse_id,
            quantity=quantity,
            comment=comment,
            requested_by=user,
        )
        if reservation.needs_delivery:
            reservation.delivery_status = DeliveryStatus.PENDING
        reservation.full_clean()
        reservation.save()
        History.objects.log(
            HistoryEvent.RESERVATION_CREATED, user, reservation,
            comment=comment,
        )
        label = _label(reservation)
        notify(
            warehouse_managers(source_warehouse.pk),
            NotificationType.RESERVATION_NEW,
            render(
                _("New reservation request #%(id)s: %(product)s, "
                  "%(quantity)s %(unit)s for %(destination)s."),
                **label,
            ),
            reservation=reservation,
        )
    return reservation


# Review by the source warehouse manager


def approve(
    reservation_id: int, user: CustomUser, comment: str = ""
) -> Reservation:
    """Moves the quantity into reserve if enough is available."""
    with transaction.atomic():
        reservation = _locked(reservation_id, user.company_id)
        _require_manager_of(user, reservation.source_warehouse_id)
        if not reservation.can_change_status_to(ReservationStatus.APPROVED):
            raise BusinessRuleError(ALREADY_PROCESSED, HTTP_409_CONFLICT)

        stock = Stock.objects.get_locked(
            company_id=reservation.company_id,
            product_id=reservation.product_id,
            warehouse_id=reservation.source_warehouse_id,
        )
        if stock.available_quantity < reservation.quantity:
            raise BusinessRuleError(
                _("Not enough available stock: %(available)s %(unit)s "
                  "available, %(requested)s requested.") % {
                    "available": format_quantity(stock.available_quantity),
                    "unit": reservation.product.get_unit_display(),
                    "requested": format_quantity(reservation.quantity),
                }
            )
        stock.change(reserved_delta=reservation.quantity)

        now = timezone.now()
        reservation.status = ReservationStatus.APPROVED
        reservation.reviewed_by = user
        reservation.reviewed_at = now
        reservation.review_comment = comment
        reservation.next_reminder_at = now + Reservation.REMINDER_INTERVAL
        reservation.save()
        History.objects.log(
            HistoryEvent.RESERVATION_APPROVED, user, reservation,
            comment=comment,
        )
        notify(
            [reservation.requested_by],
            NotificationType.RESERVATION_APPROVED,
            render(
                _("Reservation #%(id)s approved: %(product)s, "
                  "%(quantity)s %(unit)s in %(source)s."),
                **_label(reservation),
            ),
            reservation=reservation,
        )
    return reservation


def reject(
    reservation_id: int, user: CustomUser, comment: str = ""
) -> Reservation:
    """Rejects a pending request, nothing is reserved."""
    with transaction.atomic():
        reservation = _locked(reservation_id, user.company_id)
        _require_manager_of(user, reservation.source_warehouse_id)
        if not reservation.can_change_status_to(ReservationStatus.REJECTED):
            raise BusinessRuleError(ALREADY_PROCESSED, HTTP_409_CONFLICT)

        reservation.status = ReservationStatus.REJECTED
        reservation.reviewed_by = user
        reservation.reviewed_at = timezone.now()
        reservation.review_comment = comment
        reservation.save()
        History.objects.log(
            HistoryEvent.RESERVATION_REJECTED, user, reservation,
            comment=comment,
        )
        label = _label(reservation)
        message = (
            render(
                _("Reservation #%(id)s rejected: %(product)s. "
                  "Reason: %(reason)s"),
                reason=comment, **label,
            )
            if comment
            else render(
                _("Reservation #%(id)s rejected: %(product)s."), **label
            )
        )
        notify(
            [reservation.requested_by],
            NotificationType.RESERVATION_REJECTED,
            message,
            reservation=reservation,
        )
    return reservation


# Delivery to another city


def ship(reservation_id: int, user: CustomUser) -> Reservation:
    """Source manager sends the reserved goods: they leave the warehouse."""
    with transaction.atomic():
        reservation = _locked(reservation_id, user.company_id)
        _require_manager_of(user, reservation.source_warehouse_id)
        if not reservation.can_change_delivery_status_to(
            DeliveryStatus.IN_TRANSIT
        ):
            raise _delivery_error(reservation, DeliveryStatus.IN_TRANSIT)

        StockMovement(
            company_id=reservation.company_id,
            product_id=reservation.product_id,
            warehouse_id=reservation.source_warehouse_id,
            type=StockMovementType.TRANSFER_OUT,
            quantity=-reservation.quantity,
            reservation=reservation,
            comment=str(reservation.destination_warehouse),
            created_by=user,
        ).save()

        reservation.delivery_status = DeliveryStatus.IN_TRANSIT
        reservation.shipped_by = user
        reservation.shipped_at = timezone.now()
        reservation.save()
        History.objects.log(HistoryEvent.RESERVATION_SHIPPED, user, reservation)
        notify(
            warehouse_managers(reservation.destination_warehouse_id),
            NotificationType.RESERVATION_SHIPPED,
            render(
                _("Shipped to your warehouse from %(source)s: %(product)s, "
                  "%(quantity)s %(unit)s (reservation #%(id)s). "
                  "Confirm the receipt when it arrives."),
                **_label(reservation),
            ),
            reservation=reservation,
        )
    return reservation


def receive(reservation_id: int, user: CustomUser) -> Reservation:
    """Destination manager confirms the goods arrived (still reserved)."""
    with transaction.atomic():
        reservation = _locked(reservation_id, user.company_id)
        _require_manager_of(user, reservation.destination_warehouse_id)
        if not reservation.can_change_delivery_status_to(
            DeliveryStatus.DELIVERED
        ):
            raise _delivery_error(reservation, DeliveryStatus.DELIVERED)

        StockMovement(
            company_id=reservation.company_id,
            product_id=reservation.product_id,
            warehouse_id=reservation.destination_warehouse_id,
            type=StockMovementType.TRANSFER_IN,
            quantity=reservation.quantity,
            reservation=reservation,
            comment=str(reservation.source_warehouse),
            created_by=user,
        ).save()

        now = timezone.now()
        reservation.delivery_status = DeliveryStatus.DELIVERED
        reservation.received_by = user
        reservation.delivered_at = now
        # the 7-day countdown starts again in the seller's city
        reservation.next_reminder_at = now + Reservation.REMINDER_INTERVAL
        reservation.save()
        History.objects.log(
            HistoryEvent.RESERVATION_DELIVERED, user, reservation
        )
        notify(
            [reservation.requested_by],
            NotificationType.RESERVATION_DELIVERED,
            render(
                _("Reservation #%(id)s delivered to %(destination)s: "
                  "%(product)s, %(quantity)s %(unit)s."),
                **_label(reservation),
            ),
            reservation=reservation,
        )
    return reservation


# Closing: release or write-off


def _close_checks(reservation: Reservation, status: str) -> int:
    """Checks that the reservation can be closed, returns the holding warehouse."""
    if reservation.status != ReservationStatus.APPROVED:
        raise BusinessRuleError(ALREADY_PROCESSED, HTTP_409_CONFLICT)
    if not reservation.can_change_status_to(status):
        raise BusinessRuleError(
            _("The goods are on the way. Wait until they are received.")
        )
    return reservation.current_warehouse_id


def _release_locked(
    reservation: Reservation, user: CustomUser, comment: str
) -> None:
    """Frees the reserved quantity where the goods are now."""
    warehouse_id = reservation.current_warehouse_id
    stock = Stock.objects.get_locked(
        company_id=reservation.company_id,
        product_id=reservation.product_id,
        warehouse_id=warehouse_id,
    )
    stock.change(reserved_delta=-reservation.quantity)
    reservation.status = ReservationStatus.CANCELLED
    reservation.closed_by = user
    reservation.closed_at = timezone.now()
    reservation.next_reminder_at = None
    reservation.save()
    History.objects.log(
        HistoryEvent.RESERVATION_CANCELLED, user, reservation, comment=comment
    )


def release(
    reservation_id: int, user: CustomUser, comment: str = ""
) -> Reservation:
    """Manager of the warehouse holding the goods releases the reserve."""
    with transaction.atomic():
        reservation = _locked(reservation_id, user.company_id)
        warehouse_id = _close_checks(reservation, ReservationStatus.CANCELLED)
        _require_manager_of(user, warehouse_id)
        _release_locked(reservation, user, comment)
        notify(
            [reservation.requested_by],
            NotificationType.RESERVATION_CANCELLED,
            render(
                _("Reservation #%(id)s released: %(product)s, "
                  "%(quantity)s %(unit)s is available again."),
                **_label(reservation),
            ),
            reservation=reservation,
        )
    return reservation


def write_off(
    reservation_id: int, user: CustomUser, comment: str = ""
) -> Reservation:
    """The goods left the warehouse: stock and reserve go down together."""
    with transaction.atomic():
        reservation = _locked(reservation_id, user.company_id)
        warehouse_id = _close_checks(
            reservation, ReservationStatus.WRITTEN_OFF
        )
        _require_manager_of(user, warehouse_id)

        StockMovement(
            company_id=reservation.company_id,
            product_id=reservation.product_id,
            warehouse_id=warehouse_id,
            type=StockMovementType.RESERVATION_WRITE_OFF,
            quantity=-reservation.quantity,
            reservation=reservation,
            comment=comment,
            created_by=user,
        ).save()

        reservation.status = ReservationStatus.WRITTEN_OFF
        reservation.closed_by = user
        reservation.closed_at = timezone.now()
        reservation.next_reminder_at = None
        reservation.save()
        History.objects.log(
            HistoryEvent.RESERVATION_WRITTEN_OFF, user, reservation,
            comment=comment,
        )
    return reservation


# "Is the product still needed?"


def answer_reminder(
    reservation_id: int, user: CustomUser, still_needed: bool
) -> Reservation:
    """
    Seller answers the reminder: "yes" starts a new 7-day countdown,
    "no" releases the reserve.
    """
    with transaction.atomic():
        reservation = _locked(reservation_id, user.company_id)
        if reservation.requested_by_id != user.pk:
            raise BusinessRuleError(
                _("This is another seller's reservation."),
                HTTP_403_FORBIDDEN,
            )
        if not reservation.is_awaiting_answer:
            raise BusinessRuleError(
                _("There is no question to answer for this reservation."),
                HTTP_409_CONFLICT,
            )

        if still_needed:
            now = timezone.now()
            reservation.still_needed_at = now
            reservation.next_reminder_at = now + Reservation.REMINDER_INTERVAL
            reservation.save()
            History.objects.log(
                HistoryEvent.RESERVATION_STILL_NEEDED, user, reservation
            )
            return reservation

        _close_checks(reservation, ReservationStatus.CANCELLED)
        _release_locked(
            reservation, user, str(_("The seller answered: not needed"))
        )
        holder = (
            reservation.destination_warehouse_id
            if reservation.delivery_status == DeliveryStatus.DELIVERED
            else reservation.source_warehouse_id
        )
        notify(
            warehouse_managers(holder),
            NotificationType.RESERVATION_CANCELLED,
            render(
                _("Reservation #%(id)s released by the seller: %(product)s, "
                  "%(quantity)s %(unit)s is available again."),
                **_label(reservation),
            ),
            reservation=reservation,
        )
    return reservation


def process_due_reminders(
    now: Optional[datetime] = None, company_id: Optional[int] = None
) -> int:
    """
    Sends "is the product still needed?" to sellers whose reservation is due.

    Safe to run often and in parallel: every row is locked with SKIP LOCKED
    and checked again, so one reminder is sent once. Unanswered reminders
    are repeated every 24 hours.
    """
    now = now or timezone.now()
    due = Reservation.objects.due_for_reminder(now)
    if company_id is not None:
        due = due.filter(company_id=company_id)

    sent = 0
    for reservation_id in list(due.values_list("pk", flat=True)[:500]):
        with transaction.atomic():
            reservation = (
                Reservation.objects
                .due_for_reminder(now)
                .select_for_update(of=("self",), skip_locked=True)
                .select_related("product", "source_warehouse",
                                "destination_warehouse", "requested_by")
                .filter(pk=reservation_id)
                .first()
            )
            if reservation is None:
                continue
            reservation.last_reminder_at = now
            reservation.next_reminder_at = (
                now + Reservation.REMINDER_REPEAT_INTERVAL
            )
            reservation.save(
                update_fields=(
                    "last_reminder_at", "next_reminder_at", "updated_at"
                )
            )
            History.objects.log(
                HistoryEvent.RESERVATION_REMINDER_SENT, None, reservation
            )
            notify(
                [reservation.requested_by],
                NotificationType.RESERVATION_REMINDER,
                render(
                    _("Is the reserved product still needed? Reservation "
                      "#%(id)s: %(product)s, %(quantity)s %(unit)s."),
                    **_label(reservation),
                ),
                reservation=reservation,
            )
            sent += 1
    return sent


def process_reminders_on_activity(company_id: int | None) -> None:
    """
    Reminders are in-app notifications, so they are also processed when an
    employee of the company opens the app (at most every few minutes).
    The hourly job then only matters for the moment the seller logs in.
    """
    if not company_id:
        return
    key = f"reminders:company:{company_id}"
    if cache.add(key, True, timeout=settings.REMINDERS_ON_ACTIVITY_SECONDS):
        process_due_reminders(company_id=company_id)
