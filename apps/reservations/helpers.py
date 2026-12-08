# Django + DRF modules
from django.db.models import (
    DecimalField,
    F,
    OuterRef,
    Q,
    QuerySet,
    Subquery,
    Value,
)
from django.db.models.functions import Coalesce
from rest_framework.request import Request as DRFRequest

# Project modules
from apps.abstracts.choices import DeliveryStatus, ReservationStatus
from apps.abstracts.models import QUANTITY_DECIMAL_PLACES, QUANTITY_MAX_DIGITS
from apps.inventory.models import Stock
from apps.reservations.models import Reservation
from apps.users.models import CustomUser

Role = CustomUser.Role

QUANTITY_FIELD = DecimalField(
    max_digits=QUANTITY_MAX_DIGITS, decimal_places=QUANTITY_DECIMAL_PLACES
)


def held_at(warehouse_id: int) -> Q:
    """Approved reservations whose goods are now in the warehouse."""
    return Q(status=ReservationStatus.APPROVED) & (
        Q(
            source_warehouse_id=warehouse_id,
            delivery_status__in=(
                DeliveryStatus.NOT_NEEDED,
                DeliveryStatus.PENDING,
            ),
        )
        | Q(
            destination_warehouse_id=warehouse_id,
            delivery_status=DeliveryStatus.DELIVERED,
        )
    )


def visible_reservations(request: DRFRequest) -> QuerySet[Reservation]:
    """
    Reservations the user may see:
    seller — his own; manager — to or from his warehouse; admin — company.
    """
    user: CustomUser = request.user
    reservations = (
        Reservation.objects
        .filter(company_id=user.company_id)
        .select_related(
            "product",
            "source_warehouse",
            "destination_warehouse",
            "requested_by",
            "reviewed_by",
        )
        .annotate(
            # free stock at the source now: shown to the reviewing manager
            source_available=Coalesce(
                Subquery(
                    Stock.objects.filter(
                        product_id=OuterRef("product_id"),
                        warehouse_id=OuterRef("source_warehouse_id"),
                    ).values(
                        available=F("quantity") - F("reserved_quantity")
                    )[:1],
                    output_field=QUANTITY_FIELD,
                ),
                Value(0, output_field=QUANTITY_FIELD),
            )
        )
    )
    if user.role == Role.SELLER:
        return reservations.filter(requested_by=user)
    if user.role == Role.WAREHOUSE_MANAGER:
        return reservations.filter(
            Q(source_warehouse_id=user.warehouse_id)
            | Q(destination_warehouse_id=user.warehouse_id)
        )
    if user.role == Role.ADMIN:
        return reservations
    return reservations.none()


def allowed_actions(reservation: Reservation, user: CustomUser) -> list[str]:
    """What the user can do with the reservation now (buttons in the UI)."""
    actions: list[str] = []
    approved = reservation.status == ReservationStatus.APPROVED
    if user.role == Role.WAREHOUSE_MANAGER:
        mine = user.warehouse_id
        if reservation.source_warehouse_id == mine:
            if reservation.status == ReservationStatus.PENDING:
                actions += ["approve", "reject"]
            if approved and reservation.delivery_status == DeliveryStatus.PENDING:
                actions.append("ship")
        if (
            approved
            and reservation.destination_warehouse_id == mine
            and reservation.delivery_status == DeliveryStatus.IN_TRANSIT
        ):
            actions.append("receive")
        if approved and reservation.current_warehouse_id == mine:
            actions += ["release", "write_off"]
    if (
        user.role == Role.SELLER
        and reservation.requested_by_id == user.pk
        and reservation.is_awaiting_answer
    ):
        actions.append("answer")
    return actions
