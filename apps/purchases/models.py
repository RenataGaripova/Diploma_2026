# Python modules
from typing import Any

# Django modules
from django.conf import settings
from django.db.models import (
    PROTECT,
    CharField,
    CheckConstraint,
    DateTimeField,
    DecimalField,
    ForeignKey,
    Index,
    Q,
    TextField,
    UniqueConstraint,
)
from django.utils.translation import gettext_lazy as _

# Project modules
from apps.abstracts.models import (
    QUANTITY_DECIMAL_PLACES,
    QUANTITY_MAX_DIGITS,
    AbstractBaseModel,
    CompanyScopedMixin,
)
from apps.abstracts.choices import PurchaseStatus


class PurchaseRequest(CompanyScopedMixin, AbstractBaseModel):
    """
    Purchase request.
    """

    STATUS_TRANSITIONS = {
        PurchaseStatus.PENDING: (
            PurchaseStatus.APPROVED,
            PurchaseStatus.REJECTED,
            PurchaseStatus.CANCELLED,
        ),
        PurchaseStatus.APPROVED: (
            PurchaseStatus.ORDERED,
            PurchaseStatus.CANCELLED,
        ),
        PurchaseStatus.ORDERED: (
            PurchaseStatus.RECEIVED,
            PurchaseStatus.CANCELLED,
        ),
    }

    MAX_PRODUCT_NAME_LENGTH = 255
    MAX_STATUS_LENGTH = 16

    COMPANY_SCOPED_FIELDS = (
        "product",
        "destination_warehouse",
        "requested_by",
        "reviewed_by",
    )

    company = ForeignKey(
        "companies.Company",
        on_delete=PROTECT,
        related_name="purchase_requests",
        verbose_name=_("Company"),
    )
    product = ForeignKey(
        "products.Product",
        on_delete=PROTECT,
        null=True,
        blank=True,
        related_name="purchase_requests",
        verbose_name=_("Product"),
    )
    # if the product is not in the catalog yet
    product_name = CharField(
        max_length=MAX_PRODUCT_NAME_LENGTH,
        blank=True,
        verbose_name=_("Product name"),
    )
    # where the product must be brought
    destination_warehouse = ForeignKey(
        "companies.Warehouse",
        on_delete=PROTECT,
        related_name="purchase_requests",
        verbose_name=_("Destination warehouse"),
    )
    quantity = DecimalField(
        max_digits=QUANTITY_MAX_DIGITS,
        decimal_places=QUANTITY_DECIMAL_PLACES,
        verbose_name=_("Quantity"),
    )
    status = CharField(
        max_length=MAX_STATUS_LENGTH,
        choices=PurchaseStatus.choices,
        default=PurchaseStatus.PENDING,
        verbose_name=_("Status"),
    )
    comment = TextField(blank=True, verbose_name=_("Comment"))
    requested_by = ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=PROTECT,
        related_name="purchase_requests",
        verbose_name=_("Requested by"),
    )
    # who approved or rejected the request; later changes are in History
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
    review_comment = TextField(blank=True, verbose_name=_("Review comment"))

    class Meta:
        """Meta options."""

        verbose_name = _("Purchase request")
        verbose_name_plural = _("Purchase requests")
        ordering = ["-created_at"]
        indexes = [
            Index(fields=["destination_warehouse", "status"]),
            Index(fields=["requested_by", "-created_at"]),
            Index(fields=["company", "status"]),
        ]
        constraints = [
            CheckConstraint(
                condition=Q(quantity__gt=0),
                name="chk_purchase_quantity_positive",
            ),
            CheckConstraint(
                condition=Q(product__isnull=False) | ~Q(product_name=""),
                name="chk_purchase_product_or_name",
                violation_error_message=_(
                    "Choose a product from the catalog or enter its name"
                ),
            ),
            # target of composite foreign keys (purchase_request_id, company_id)
            UniqueConstraint(
                fields=["id", "company"],
                name="uq_purchase_id_company",
            ),
        ]

    def __str__(self):
        """Returns string representation of an object"""
        return f"#{self.pk} {self.display_name} × {self.quantity}"

    @property
    def display_name(self) -> str:
        """Returns catalog product name or the name entered by the seller."""
        return self.product.name if self.product_id else self.product_name

    def can_change_status_to(self, status: str) -> bool:
        """Returns True if the request can move to the given status now."""
        return status in self.STATUS_TRANSITIONS.get(self.status, ())

    def clean_fields(self, exclude: Any = None) -> None:
        """Strips spaces around product name."""
        self.product_name = (self.product_name or "").strip()
        super().clean_fields(exclude=exclude)
