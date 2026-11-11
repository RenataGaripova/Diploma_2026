# Python modules
from typing import Any

# Django modules
from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.serializers.json import DjangoJSONEncoder
from django.db.models import (
    CASCADE,
    PROTECT,
    CharField,
    CheckConstraint,
    DateTimeField,
    ForeignKey,
    Index,
    JSONField,
    Manager,
    Model,
    Q,
    TextField,
)
from django.utils.translation import gettext_lazy as _

# Project modules
from apps.abstracts.models import CompanyScopedMixin
from apps.abstracts.choices import (
    HistoryEvent,
    TARGET_FIELD_BY_MODEL,
    TARGET_FIELDS,
    EVENT_TARGETS,
)


def event_target_condition() -> Q:
    """Returns Q: the row points exactly to the object of its event."""
    condition = Q()
    for target, events in EVENT_TARGETS.items():
        group = Q(event__in=[event.value for event in events])
        for field in TARGET_FIELDS:
            group &= Q(**{f"{field}__isnull": field != target})
        condition |= group
    return condition


class HistoryManager(Manager):
    """Manager for History model."""

    def log(
        self,
        event: str,
        user: Any,
        target: Model,
        comment: str = "",
        details: dict[str, Any] | None = None,
    ) -> "History":
        """Validates and saves a record of a staff action."""
        field = TARGET_FIELD_BY_MODEL[target._meta.label_lower]
        record = self.model(
            event=event,
            user=user,
            company_id=target.pk if field is None else target.company_id,
            comment=comment,
            details=details or {},
            **({field: target} if field else {}),
        )
        record.full_clean()
        record.save()
        return record


class History(CompanyScopedMixin, Model):
    """History of staff actions: who did what and to which object."""

    MAX_EVENT_LENGTH = 32

    COMPANY_SCOPED_FIELDS = TARGET_FIELDS

    company = ForeignKey(
        "companies.Company",
        on_delete=PROTECT,
        related_name="history",
        verbose_name=_("Company"),
    )
    event = CharField(
        max_length=MAX_EVENT_LENGTH,
        choices=HistoryEvent.choices,
        verbose_name=_("Event"),
    )
    # who did it; empty for system actions, e.g. a reminder sent by schedule
    user = ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=PROTECT,
        null=True,
        blank=True,
        related_name="actions",
        verbose_name=_("Performed by"),
    )
    # Object of the action, exactly one per event (see EVENT_TARGETS)
    warehouse = ForeignKey(
        "companies.Warehouse",
        on_delete=CASCADE,
        null=True,
        blank=True,
        related_name="history",
        verbose_name=_("Warehouse"),
    )
    employee = ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=CASCADE,
        null=True,
        blank=True,
        related_name="history",
        verbose_name=_("Employee"),
    )
    product = ForeignKey(
        "products.Product",
        on_delete=CASCADE,
        null=True,
        blank=True,
        related_name="history",
        verbose_name=_("Product"),
    )
    reservation = ForeignKey(
        "reservations.Reservation",
        on_delete=CASCADE,
        null=True,
        blank=True,
        related_name="history",
        verbose_name=_("Reservation"),
    )
    purchase_request = ForeignKey(
        "purchases.PurchaseRequest",
        on_delete=CASCADE,
        null=True,
        blank=True,
        related_name="history",
        verbose_name=_("Purchase request"),
    )

    comment = TextField(blank=True, verbose_name=_("Comment"))
    details = JSONField(
        default=dict,
        blank=True,
        encoder=DjangoJSONEncoder,
        verbose_name=_("Details"),
    )
    created_at = DateTimeField(auto_now_add=True, verbose_name=_("Created at"))

    objects = HistoryManager()

    class Meta:
        """Meta options."""

        verbose_name = _("History record")
        verbose_name_plural = _("History")
        ordering = ["-created_at"]
        indexes = [
            Index(fields=["company", "-created_at"]),
            Index(fields=["user", "-created_at"]),
        ]
        constraints = [
            CheckConstraint(
                condition=event_target_condition(),
                name="chk_history_event_target",
                violation_error_message=_(
                    "The event does not match the object it points to"
                ),
            ),
        ]

    def __str__(self):
        """Returns string representation of an object"""
        return self.get_event_display()

    def clean(self) -> None:
        """Validates that the user acts within the record's company."""
        super().clean()
        # platform admin has no company and may act on any company
        if (
            self.user_id
            and self.company_id
            and self.user.company_id not in (None, self.company_id)
        ):
            raise ValidationError({"user": _("Belongs to another company")})
