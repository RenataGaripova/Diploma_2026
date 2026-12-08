# Django modules
from django.conf import settings
from django.db.models import (
    CASCADE,
    PROTECT,
    BooleanField,
    CharField,
    CheckConstraint,
    ForeignKey,
    Index,
    Q,
    TextField,
)
from django.utils.translation import gettext_lazy as _

# Project modules
from apps.abstracts.models import AbstractBaseModel, CompanyScopedMixin
from apps.abstracts.choices import NotificationType


class Notification(CompanyScopedMixin, AbstractBaseModel):
    """In-app notification for a user."""

    MAX_TYPE_LENGTH = 32

    COMPANY_SCOPED_FIELDS = ("user", "reservation", "purchase_request")

    company = ForeignKey(
        "companies.Company",
        on_delete=PROTECT,
        related_name="notifications",
        verbose_name=_("Company"),
    )
    # recipient
    user = ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=CASCADE,
        related_name="notifications",
        verbose_name=_("User"),
    )
    type = CharField(
        max_length=MAX_TYPE_LENGTH,
        choices=NotificationType.choices,
        verbose_name=_("Type"),
    )
    reservation = ForeignKey(
        "reservations.Reservation",
        on_delete=CASCADE,
        null=True,
        blank=True,
        related_name="notifications",
        verbose_name=_("Reservation"),
    )
    purchase_request = ForeignKey(
        "purchases.PurchaseRequest",
        on_delete=CASCADE,
        null=True,
        blank=True,
        related_name="notifications",
        verbose_name=_("Purchase request"),
    )
    message = TextField(blank=True, verbose_name=_("Message"))
    is_read = BooleanField(default=False, verbose_name=_("Is read?"))

    class Meta:
        """Meta options."""

        verbose_name = _("Notification")
        verbose_name_plural = _("Notifications")
        ordering = ["-created_at"]
        indexes = [
            Index(fields=["user", "is_read", "-created_at"]),
        ]
        constraints = [
            # reservation notifications point to a reservation,
            # purchase notifications to a purchase request
            CheckConstraint(
                condition=(
                    Q(
                        type__in=[
                            "reservation_new",
                            "reservation_approved",
                            "reservation_rejected",
                            "reservation_cancelled",
                            "reservation_delivered",
                            "reservation_shipped",
                            "reservation_reminder",
                        ],
                        reservation__isnull=False,
                        purchase_request__isnull=True,
                    )
                    | Q(
                        type__in=["purchase_new", "purchase_status"],
                        purchase_request__isnull=False,
                        reservation__isnull=True,
                    )
                ),
                name="chk_notification_target",
            ),
        ]

    def __str__(self):
        """Returns string representation of an object"""
        return f"{self.get_type_display()} → {self.user}"
