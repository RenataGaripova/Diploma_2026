# Django modules
from django.db.models import (
    TextChoices,
)
from django.utils.translation import gettext_lazy as _

# Project modules


class PurchaseStatus(TextChoices):
    """Purchase request statuses."""

    PENDING = "pending", _("Pending review")
    APPROVED = "approved", _("Approved")
    REJECTED = "rejected", _("Rejected")
    ORDERED = "ordered", _("Ordered")
    RECEIVED = "received", _("Received")
    CANCELLED = "cancelled", _("Cancelled")


class ReservationStatus(TextChoices):
    """Reservation request statuses."""

    PENDING = "pending", _("Pending approval")
    APPROVED = "approved", _("Confirmed")
    REJECTED = "rejected", _("Rejected")
    CANCELLED = "cancelled", _("Released")
    WRITTEN_OFF = "written_off", _("Written off")


class DeliveryStatus(TextChoices):
    """Delivery statuses of an inter-warehouse transfer."""

    NOT_NEEDED = "not_needed", _("Not needed")
    PENDING = "pending", _("Awaiting shipment")
    IN_TRANSIT = "in_transit", _("In transit")
    DELIVERED = "delivered", _("Delivered")


class StockMovementType(TextChoices):
    """Types of stock operations."""

    RECEIPT = "receipt", _("Receipt")
    ADJUSTMENT = "adjustment", _("Manual adjustment")
    RESERVATION_WRITE_OFF = (
        "reservation_write_off",
        _("Reservation write-off"),
    )
    WRITE_OFF = "write_off", _("Write-off (defect)")
    TRANSFER_OUT = "transfer_out", _("Shipment")
    TRANSFER_IN = "transfer_in", _("Receiving")


class NotificationType(TextChoices):
    """Notification types."""

    # to the source warehouse manager
    RESERVATION_NEW = "reservation_new", _("New reservation request")
    # to the seller
    RESERVATION_APPROVED = (
        "reservation_approved",
        _("Reservation approved"),
    )
    RESERVATION_REJECTED = (
        "reservation_rejected",
        _("Reservation rejected"),
    )
    RESERVATION_CANCELLED = (
        "reservation_cancelled",
        _("Reservation released"),
    )
    RESERVATION_DELIVERED = (
        "reservation_delivered",
        _("Reserved product delivered"),
    )
    # to the destination warehouse manager
    RESERVATION_SHIPPED = (
        "reservation_shipped",
        _("Reserved product shipped to your warehouse"),
    )
    RESERVATION_REMINDER = (
        "reservation_reminder",
        _("Is the reserved product still needed?"),
    )
    # to admins and the destination warehouse manager
    PURCHASE_NEW = "purchase_new", _("New purchase request")
    # to the seller
    PURCHASE_STATUS = (
        "purchase_status",
        _("Purchase request status changed"),
    )


class Unit(TextChoices):
    """Units of measurement."""

    PIECE = "pcs", _("pcs")
    KILOGRAM = "kg", _("kg")
    LITER = "l", _("l")
    METER = "m", _("m")
    PACK = "pack", _("pack")


class InvitationStatus(TextChoices):
    """Statuses of an employee invitation."""

    PENDING = "pending", _("Pending")
    ACCEPTED = "accepted", _("Accepted")
    CANCELLED = "cancelled", _("Cancelled")


class HistoryEvent(TextChoices):
    """Staff actions recorded in the history."""

    # Platform admin
    COMPANY_CREATED = "company_created", _("Company created")
    COMPANY_ACTIVATED = "company_activated", _("Company activated")
    COMPANY_DEACTIVATED = "company_deactivated", _("Company deactivated")

    # Company admin
    WAREHOUSE_CREATED = "warehouse_created", _("Warehouse created")
    WAREHOUSE_UPDATED = "warehouse_updated", _("Warehouse updated")
    USER_CREATED = "user_created", _("Employee created")
    USER_UPDATED = "user_updated", _("Employee data changed")
    USER_ROLE_CHANGED = "user_role_changed", _("Role changed")
    USER_WAREHOUSE_CHANGED = (
        "user_warehouse_changed",
        _("Employee warehouse changed"),
    )
    USER_DEACTIVATED = "user_deactivated", _("Employee deactivated")
    USER_ACTIVATED = "user_activated", _("Employee activated")
    USER_PASSWORD_CHANGED = "user_password_changed", _("Password changed")

    # Catalog
    PRODUCT_CREATED = "product_created", _("Product created")
    PRODUCT_UPDATED = "product_updated", _("Product updated")

    # Stock
    STOCK_RECEIVED = "stock_received", _("Product received to warehouse")
    STOCK_ADJUSTED = "stock_adjusted", _("Stock corrected")
    STOCK_WRITTEN_OFF = "stock_written_off", _("Stock written off (defect)")
    STOCK_MIN_CHANGED = "stock_min_changed", _("Minimum quantity changed")

    # Reservations and transfers
    RESERVATION_CREATED = (
        "reservation_created",
        _("Reservation request created"),
    )
    RESERVATION_APPROVED = "reservation_approved", _("Reservation approved")
    RESERVATION_REJECTED = "reservation_rejected", _("Reservation rejected")
    RESERVATION_SHIPPED = "reservation_shipped", _("Reserved product shipped")
    RESERVATION_DELIVERED = (
        "reservation_delivered",
        _("Reserved product delivered"),
    )
    RESERVATION_REMINDER_SENT = "reservation_reminder_sent", _("Reminder sent")
    RESERVATION_STILL_NEEDED = (
        "reservation_still_needed",
        _("Seller confirmed the product is needed"),
    )
    RESERVATION_CANCELLED = "reservation_cancelled", _("Reservation released")
    RESERVATION_WRITTEN_OFF = (
        "reservation_written_off",
        _("Reservation written off"),
    )

    # Purchases
    PURCHASE_CREATED = "purchase_created", _("Purchase request created")
    PURCHASE_APPROVED = "purchase_approved", _("Purchase request approved")
    PURCHASE_REJECTED = "purchase_rejected", _("Purchase request rejected")
    PURCHASE_ORDERED = "purchase_ordered", _("Product ordered")
    PURCHASE_RECEIVED = "purchase_received", _("Purchased product received")
    PURCHASE_CANCELLED = "purchase_cancelled", _("Purchase request cancelled")


# Which object each event is about: History field -> events.
# Company events point only to the company, every other event points
# to exactly one object.
EVENT_TARGETS: dict[str | None, tuple[HistoryEvent, ...]] = {
    None: (
        HistoryEvent.COMPANY_CREATED,
        HistoryEvent.COMPANY_ACTIVATED,
        HistoryEvent.COMPANY_DEACTIVATED,
    ),
    "warehouse": (
        HistoryEvent.WAREHOUSE_CREATED,
        HistoryEvent.WAREHOUSE_UPDATED,
    ),
    "employee": (
        HistoryEvent.USER_CREATED,
        HistoryEvent.USER_UPDATED,
        HistoryEvent.USER_ROLE_CHANGED,
        HistoryEvent.USER_WAREHOUSE_CHANGED,
        HistoryEvent.USER_DEACTIVATED,
        HistoryEvent.USER_ACTIVATED,
        HistoryEvent.USER_PASSWORD_CHANGED,
    ),
    "product": (
        HistoryEvent.PRODUCT_CREATED,
        HistoryEvent.PRODUCT_UPDATED,
        HistoryEvent.STOCK_RECEIVED,
        HistoryEvent.STOCK_ADJUSTED,
        HistoryEvent.STOCK_WRITTEN_OFF,
        HistoryEvent.STOCK_MIN_CHANGED,
    ),
    "reservation": (
        HistoryEvent.RESERVATION_CREATED,
        HistoryEvent.RESERVATION_APPROVED,
        HistoryEvent.RESERVATION_REJECTED,
        HistoryEvent.RESERVATION_SHIPPED,
        HistoryEvent.RESERVATION_DELIVERED,
        HistoryEvent.RESERVATION_REMINDER_SENT,
        HistoryEvent.RESERVATION_STILL_NEEDED,
        HistoryEvent.RESERVATION_CANCELLED,
        HistoryEvent.RESERVATION_WRITTEN_OFF,
    ),
    "purchase_request": (
        HistoryEvent.PURCHASE_CREATED,
        HistoryEvent.PURCHASE_APPROVED,
        HistoryEvent.PURCHASE_REJECTED,
        HistoryEvent.PURCHASE_ORDERED,
        HistoryEvent.PURCHASE_RECEIVED,
        HistoryEvent.PURCHASE_CANCELLED,
    ),
}
TARGET_FIELDS = tuple(field for field in EVENT_TARGETS if field)

# Model of the target object -> History field (None: the company itself)
TARGET_FIELD_BY_MODEL = {
    "companies.company": None,
    "companies.warehouse": "warehouse",
    "users.customuser": "employee",
    "products.product": "product",
    "reservations.reservation": "reservation",
    "purchases.purchaserequest": "purchase_request",
}
