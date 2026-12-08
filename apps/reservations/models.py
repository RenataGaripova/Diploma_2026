# Python modules
from datetime import datetime, timedelta
from typing import Any

# Django modules
from django.conf import settings
from django.db.models import (
    PROTECT,
    CharField,
    CheckConstraint,
    DateTimeField,
    DecimalField,
    F,
    ForeignKey,
    Index,
    Q,
    QuerySet,
    TextField,
    UniqueConstraint,
)
from django.utils import timezone
from django.utils.translation import gettext_lazy as _

# Project modules
from apps.abstracts.models import (
    QUANTITY_DECIMAL_PLACES,
    QUANTITY_MAX_DIGITS,
    AbstractBaseModel,
    CompanyScopedMixin,
)
from apps.abstracts.choices import DeliveryStatus, ReservationStatus


class ReservationQuerySet(QuerySet):
    """QuerySet for Reservation model."""

    def due_for_reminder(
        self, now: datetime | None = None
    ) -> "ReservationQuerySet":
        """
        Approved reservations whose seller must be asked "still needed?".
        Goods on the way are skipped: the countdown restarts on delivery.
        """
        return self.filter(
            status=ReservationStatus.APPROVED,
            next_reminder_at__lte=now or timezone.now(),
        ).exclude(delivery_status=DeliveryStatus.IN_TRANSIT)

    def awaiting_answer(self) -> "ReservationQuerySet":
        """Reservations whose seller got a reminder and has not answered."""
        return self.filter(
            Q(still_needed_at__isnull=True)
            | Q(still_needed_at__lt=F("last_reminder_at")),
            status=ReservationStatus.APPROVED,
            last_reminder_at__isnull=False,
        )

    def transfers(self) -> "ReservationQuerySet":
        """
        Inter-warehouse transfers: approved reservations that need delivery
        and closed ones that were delivered.
        """
        return self.exclude(delivery_status=DeliveryStatus.NOT_NEEDED).filter(
            Q(status=ReservationStatus.APPROVED)
            | Q(delivery_status=DeliveryStatus.DELIVERED)
        )


class Reservation(CompanyScopedMixin, AbstractBaseModel):
    """Reservation request table."""

    CLOSED_STATUSES = (
        ReservationStatus.CANCELLED,
        ReservationStatus.WRITTEN_OFF,
    )
    STATUS_TRANSITIONS = {
        ReservationStatus.PENDING: (
            ReservationStatus.APPROVED,
            ReservationStatus.REJECTED,
        ),
        ReservationStatus.APPROVED: (
            ReservationStatus.CANCELLED,
            ReservationStatus.WRITTEN_OFF,
        ),
    }
    DELIVERY_TRANSITIONS = {
        DeliveryStatus.PENDING: DeliveryStatus.IN_TRANSIT,
        DeliveryStatus.IN_TRANSIT: DeliveryStatus.DELIVERED,
    }
    # "Is the product still needed?" 7 days after approval or after the
    # last "yes"; repeated every 24 hours while the seller does not answer
    REMINDER_INTERVAL = timedelta(days=7)
    REMINDER_REPEAT_INTERVAL = timedelta(hours=24)

    MAX_STATUS_LENGTH = 16

    COMPANY_SCOPED_FIELDS = (
        "product",
        "source_warehouse",
        "destination_warehouse",
        "requested_by",
        "reviewed_by",
        "shipped_by",
        "received_by",
        "closed_by",
    )

    company = ForeignKey(
        "companies.Company",
        on_delete=PROTECT,
        related_name="reservations",
        verbose_name=_("Company"),
    )
    product = ForeignKey(
        "products.Product",
        on_delete=PROTECT,
        related_name="reservations",
        verbose_name=_("Product"),
    )
    source_warehouse = ForeignKey(
        "companies.Warehouse",
        on_delete=PROTECT,
        related_name="outgoing_reservations",
        verbose_name=_("Source warehouse"),
    )
    # seller's city, the product is delivered here if it differs from source
    destination_warehouse = ForeignKey(
        "companies.Warehouse",
        on_delete=PROTECT,
        related_name="incoming_reservations",
        verbose_name=_("Destination warehouse"),
    )
    quantity = DecimalField(
        max_digits=QUANTITY_MAX_DIGITS,
        decimal_places=QUANTITY_DECIMAL_PLACES,
        verbose_name=_("Quantity"),
    )
    status = CharField(
        max_length=MAX_STATUS_LENGTH,
        choices=ReservationStatus.choices,
        default=ReservationStatus.PENDING,
        verbose_name=_("Status"),
    )
    delivery_status = CharField(
        max_length=MAX_STATUS_LENGTH,
        choices=DeliveryStatus.choices,
        default=DeliveryStatus.NOT_NEEDED,
        verbose_name=_("Delivery status"),
    )
    # seller's comment, e.g. for which client
    comment = TextField(blank=True, verbose_name=_("Comment"))
    requested_by = ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=PROTECT,
        related_name="reservations",
        verbose_name=_("Requested by"),
    )

    # Review by the source warehouse manager
    reviewed_by = ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=PROTECT,
        null=True,
        blank=True,
        related_name="+",
        verbose_name=_("Reviewed by"),
    )
    reviewed_at = DateTimeField(
        null=True, blank=True, verbose_name=_("Reviewed at")
    )
    # e.g. rejection reason
    review_comment = TextField(blank=True, verbose_name=_("Review comment"))

    # Delivery to another city
    shipped_by = ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=PROTECT,
        null=True,
        blank=True,
        related_name="+",
        verbose_name=_("Shipped by"),
    )
    shipped_at = DateTimeField(
        null=True, blank=True, verbose_name=_("Shipped at")
    )
    received_by = ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=PROTECT,
        null=True,
        blank=True,
        related_name="+",
        verbose_name=_("Received by"),
    )
    delivered_at = DateTimeField(
        null=True, blank=True, verbose_name=_("Delivered at")
    )

    # Release or write-off
    closed_by = ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=PROTECT,
        null=True,
        blank=True,
        related_name="+",
        verbose_name=_("Closed by"),
    )
    closed_at = DateTimeField(
        null=True, blank=True, verbose_name=_("Closed at")
    )

    # Reminders "is the product still needed?" (see REMINDER_INTERVAL)
    next_reminder_at = DateTimeField(
        null=True, blank=True, verbose_name=_("Next reminder at")
    )
    last_reminder_at = DateTimeField(
        null=True, blank=True, verbose_name=_("Last reminder at")
    )
    # last time the seller answered "yes, still needed"
    still_needed_at = DateTimeField(
        null=True, blank=True, verbose_name=_("Still needed confirmed at")
    )

    objects = ReservationQuerySet.as_manager()

    class Meta:
        """Meta options."""

        verbose_name = _("Reservation")
        verbose_name_plural = _("Reservations")
        ordering = ["-created_at"]
        indexes = [
            Index(fields=["source_warehouse", "status"]),
            Index(fields=["destination_warehouse", "delivery_status"]),
            Index(fields=["requested_by", "-created_at"]),
            Index(fields=["company", "status"]),
            Index(
                fields=["next_reminder_at"],
                condition=Q(status="approved"),
                name="idx_reservation_reminder",
            ),
        ]
        constraints = [
            CheckConstraint(
                condition=Q(quantity__gt=0),
                name="chk_reservation_quantity_positive",
            ),
            # delivery is needed only when the product goes to another warehouse
            CheckConstraint(
                condition=(
                    Q(
                        destination_warehouse=F("source_warehouse"),
                        delivery_status="not_needed",
                    )
                    | (
                        ~Q(destination_warehouse=F("source_warehouse"))
                        & ~Q(delivery_status="not_needed")
                    )
                ),
                name="chk_reservation_delivery_needed",
            ),
            # only approved requests are shipped; goods in transit can be
            # neither released nor written off
            CheckConstraint(
                condition=(
                    Q(delivery_status__in=["not_needed", "pending"])
                    | Q(delivery_status="in_transit", status="approved")
                    | Q(
                        delivery_status="delivered",
                        status__in=["approved", "cancelled", "written_off"],
                    )
                ),
                name="chk_reservation_delivery_status",
            ),
            # target of composite foreign keys (reservation_id, company_id)
            UniqueConstraint(
                fields=["id", "company"],
                name="uq_reservation_id_company",
            ),
        ]

    def __str__(self):
        """Returns string representation of an object"""
        return f"#{self.pk} {self.product} × {self.quantity}"

    @property
    def needs_delivery(self) -> bool:
        """Returns True if the product must be delivered to another city."""
        return self.source_warehouse_id != self.destination_warehouse_id

    @property
    def current_warehouse_id(self) -> int | None:
        """Returns the warehouse holding the reserved goods (None in transit)."""
        if self.delivery_status == DeliveryStatus.DELIVERED:
            return self.destination_warehouse_id
        if self.delivery_status == DeliveryStatus.IN_TRANSIT:
            return None
        return self.source_warehouse_id

    @property
    def is_awaiting_answer(self) -> bool:
        """Returns True if the seller got a reminder and has not answered."""
        return (
            self.status == ReservationStatus.APPROVED
            and self.last_reminder_at is not None
            and (
                self.still_needed_at is None
                or self.still_needed_at < self.last_reminder_at
            )
        )

    def can_change_status_to(self, status: str) -> bool:
        """Returns True if the request can move to the given status now."""
        if status not in self.STATUS_TRANSITIONS.get(self.status, ()):
            return False
        # reserved goods on the way can be neither released nor written off
        return not (
            status in self.CLOSED_STATUSES
            and self.delivery_status == DeliveryStatus.IN_TRANSIT
        )

    def can_change_delivery_status_to(self, delivery_status: str) -> bool:
        """Returns True if the delivery can move to the given status now."""
        return (
            self.status == ReservationStatus.APPROVED
            and self.DELIVERY_TRANSITIONS.get(self.delivery_status)
            == delivery_status
        )

    def save(self, *args: Any, **kwargs: Any) -> None:
        """Sets delivery status of a new request from its warehouses."""
        if (
            self._state.adding
            and self.needs_delivery
            and self.delivery_status == DeliveryStatus.NOT_NEEDED
        ):
            self.delivery_status = DeliveryStatus.PENDING
        super().save(*args, **kwargs)
