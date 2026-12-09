"""
Read-only analyses for the assistant, always limited to what the asking
employee may see (company from the account, warehouse rules by role).

The numbers come from here, never from a language model: a model may only
phrase them.
"""

# Python modules
from datetime import timedelta
from decimal import Decimal
from typing import Any

# Django modules
from django.db.models import Q, Sum
from django.utils import timezone
from rest_framework.request import Request as DRFRequest

# Project modules
from apps.abstracts.choices import (
    DeliveryStatus,
    ReservationStatus,
    StockMovementType,
)
from apps.companies.models import Warehouse
from apps.inventory.helpers import company_stock
from apps.inventory.models import StockMovement
from apps.reservations.helpers import visible_reservations
from apps.reservations.models import Reservation
from apps.users.models import CustomUser

Role = CustomUser.Role

# "Low stock" (see .blueprint research): at or below the minimum level set
# by the manager, or less than COVER_DAYS of goods at the pace of the last
# PACE_DAYS, counted only with at least MIN_MOVEMENTS outgoing movements.
COVER_DAYS = 7
PACE_DAYS = 30
MIN_MOVEMENTS = 5
OUTGOING = (
    StockMovementType.RESERVATION_WRITE_OFF,
    StockMovementType.WRITE_OFF,
    StockMovementType.TRANSFER_OUT,
)
STALE_PENDING = timedelta(hours=24)
OLD_RESERVE = timedelta(days=14)
MAX_ITEMS = 50


def _number(value: Decimal | None) -> str | None:
    """Decimal as a short string: 120.000 -> "120"."""
    if value is None:
        return None
    return f"{Decimal(value).normalize():f}"


def _scope_stock(request: DRFRequest):
    """Managers analyse their own warehouse, others the whole company."""
    rows = company_stock(request)
    if request.user.role == Role.WAREHOUSE_MANAGER:
        rows = rows.filter(warehouse_id=request.user.warehouse_id)
    return rows


def low_stock(request: DRFRequest) -> list[dict[str, Any]]:
    """Products that are running out, with the reason."""
    since = timezone.now() - timedelta(days=PACE_DAYS)
    rows = list(_scope_stock(request).order_by("product__name"))
    outgoing: dict[tuple[int, int], tuple[Decimal, int]] = {}
    pace = (
        StockMovement.objects
        .filter(
            company_id=request.user.company_id,
            type__in=OUTGOING,
            created_at__gte=since,
        )
        .values("product_id", "warehouse_id")
        .annotate(total=Sum("quantity"))
    )
    counts = (
        StockMovement.objects
        .filter(company_id=request.user.company_id, type__in=OUTGOING,
                created_at__gte=since)
        .values_list("product_id", "warehouse_id")
    )
    count_map: dict[tuple[int, int], int] = {}
    for key in counts:
        count_map[key] = count_map.get(key, 0) + 1
    for row in pace:
        key = (row["product_id"], row["warehouse_id"])
        outgoing[key] = (-row["total"], count_map.get(key, 0))

    items: list[dict[str, Any]] = []
    for row in rows:
        available = row.quantity - row.reserved_quantity
        out_total, out_count = outgoing.get(
            (row.product_id, row.warehouse_id), (Decimal("0"), 0)
        )
        days_left = None
        if out_count >= MIN_MOVEMENTS and out_total > 0:
            days_left = available / (out_total / PACE_DAYS)
        below_min = (
            row.min_quantity is not None and available <= row.min_quantity
        )
        fast = days_left is not None and days_left < COVER_DAYS
        if not (below_min or fast):
            continue
        items.append({
            "product": {"id": row.product_id, "name": row.product.name,
                        "sku": row.product.sku,
                        "unit": row.product.get_unit_display()},
            "warehouse": {"id": row.warehouse_id, "name": row.warehouse.name,
                          "city": row.warehouse.city},
            "available": _number(available),
            "min_quantity": _number(row.min_quantity),
            "outgoing_30_days": _number(out_total),
            "days_left": (
                round(float(days_left), 1) if days_left is not None else None
            ),
            "reason": "below_min" if below_min else "fast",
        })
    return items[:MAX_ITEMS]


def attention(request: DRFRequest) -> list[dict[str, Any]]:
    """Reservations that wait for someone, most urgent first."""
    user: CustomUser = request.user
    now = timezone.now()
    reservations = visible_reservations(request)
    awaiting = set(
        Reservation.objects.awaiting_answer()
        .filter(company_id=user.company_id).values_list("pk", flat=True)
    )
    condition = (
        Q(pk__in=awaiting)
        | Q(status=ReservationStatus.PENDING,
            created_at__lt=now - STALE_PENDING)
        | Q(status=ReservationStatus.APPROVED,
            reviewed_at__lt=now - OLD_RESERVE)
    )
    if user.role == Role.WAREHOUSE_MANAGER:
        condition |= Q(
            status=ReservationStatus.APPROVED,
            source_warehouse_id=user.warehouse_id,
            delivery_status=DeliveryStatus.PENDING,
        ) | Q(
            status=ReservationStatus.APPROVED,
            destination_warehouse_id=user.warehouse_id,
            delivery_status=DeliveryStatus.IN_TRANSIT,
        )
    if user.role == Role.SELLER:
        condition |= Q(
            status=ReservationStatus.APPROVED,
            delivery_status=DeliveryStatus.DELIVERED,
            delivered_at__gte=now - timedelta(days=3),
        )

    order = {"awaiting_answer": 0, "to_receive": 1, "to_ship": 2,
             "stale_pending": 3, "delivered": 4, "old_reserve": 5}
    items: list[dict[str, Any]] = []
    for reservation in reservations.filter(condition)[:200]:
        if reservation.pk in awaiting:
            reason = "awaiting_answer"
        elif reservation.status == ReservationStatus.PENDING:
            reason = "stale_pending"
        elif (
            reservation.delivery_status == DeliveryStatus.IN_TRANSIT
            and reservation.destination_warehouse_id == user.warehouse_id
        ):
            reason = "to_receive"
        elif (
            reservation.delivery_status == DeliveryStatus.PENDING
            and reservation.source_warehouse_id == user.warehouse_id
            and user.role == Role.WAREHOUSE_MANAGER
        ):
            reason = "to_ship"
        elif reservation.delivery_status == DeliveryStatus.DELIVERED and (
            reservation.delivered_at
            and reservation.delivered_at >= now - timedelta(days=3)
            and user.role == Role.SELLER
        ):
            reason = "delivered"
        else:
            reason = "old_reserve"
        since = {
            "awaiting_answer": reservation.last_reminder_at,
            "stale_pending": reservation.created_at,
            "to_receive": reservation.shipped_at,
            "to_ship": reservation.reviewed_at,
            "delivered": reservation.delivered_at,
            "old_reserve": reservation.reviewed_at,
        }[reason]
        items.append({
            "id": reservation.pk,
            "reason": reason,
            "since": since.isoformat() if since else None,
            "status": reservation.status,
            "delivery_status": reservation.delivery_status,
            "product": {"id": reservation.product_id,
                        "name": reservation.product.name,
                        "unit": reservation.product.get_unit_display()},
            "quantity": _number(reservation.quantity),
            "source": reservation.source_warehouse.city,
            "destination": reservation.destination_warehouse.city,
            "requested_by": reservation.requested_by.full_name,
        })
    items.sort(key=lambda item: (order[item["reason"]], item["since"] or ""))
    return items[:MAX_ITEMS]


def stock_summary(request: DRFRequest) -> dict[str, Any]:
    """Totals per warehouse and the most reserved products."""
    rows = _scope_stock(request)
    warehouses: dict[int, dict[str, Any]] = {}
    products: dict[int, dict[str, Any]] = {}
    for row in rows:
        w = warehouses.setdefault(row.warehouse_id, {
            "id": row.warehouse_id, "name": row.warehouse.name,
            "city": row.warehouse.city, "positions": 0,
            "quantity": Decimal("0"), "reserved": Decimal("0"),
            "out_of_stock": 0,
        })
        if row.quantity > 0:
            w["positions"] += 1
        w["quantity"] += row.quantity
        w["reserved"] += row.reserved_quantity
        if row.quantity - row.reserved_quantity <= 0 and row.quantity > 0:
            w["out_of_stock"] += 1
        p = products.setdefault(row.product_id, {
            "id": row.product_id, "name": row.product.name,
            "unit": row.product.get_unit_display(),
            "quantity": Decimal("0"), "reserved": Decimal("0"),
        })
        p["quantity"] += row.quantity
        p["reserved"] += row.reserved_quantity

    for w in warehouses.values():
        w["available"] = _number(w["quantity"] - w["reserved"])
        w["quantity"], w["reserved"] = (
            _number(w["quantity"]), _number(w["reserved"])
        )
    most_reserved = sorted(
        (p for p in products.values() if p["quantity"] > 0),
        key=lambda p: (p["reserved"] / p["quantity"], p["reserved"]),
        reverse=True,
    )[:5]
    for p in most_reserved:
        p["share_reserved"] = round(float(p["reserved"] / p["quantity"]), 2)
        p["available"] = _number(p["quantity"] - p["reserved"])
        p["quantity"], p["reserved"] = (
            _number(p["quantity"]), _number(p["reserved"])
        )
    return {
        "warehouses": sorted(warehouses.values(), key=lambda w: w["city"]),
        "most_reserved": [p for p in most_reserved if p["reserved"] != "0"],
        "products": len(products),
    }


def _matches(word: str) -> Q:
    return (
        Q(product__name__icontains=word)
        | Q(product__sku__icontains=word)
        | Q(warehouse__city__icontains=word)
    )


MIN_PREFIX = 3


def find_product(request: DRFRequest, words: str) -> list[dict[str, Any]]:
    """
    Availability of products matching the words, by warehouse.

    Russian words change their endings ("щиток", "щитков", "кабеля"), so
    for every word the longest beginning that matches something in the
    company's stock is used; a word that matches nothing ("для", "дома") is
    ignored. A word may also name the city: "кабеля в Алматы".
    """
    stock = company_stock(request)
    cities = list(
        Warehouse.objects.filter(
            company_id=request.user.company_id, is_active=True
        ).values_list("city", flat=True)
    )
    rows = stock
    used = 0
    for word in words.split()[:6]:
        prefixes = [word] if len(word) < MIN_PREFIX else [
            word[:end] for end in range(len(word), MIN_PREFIX - 1, -1)
        ]
        for prefix in prefixes:
            city = next(
                (c for c in cities if c.lower().startswith(prefix)), None
            )
            if city and len(prefix) >= min(len(word), 4):
                rows = rows.filter(warehouse__city=city)
                used += 1
                break
            if stock.filter(_matches(prefix)).exists():
                rows = rows.filter(_matches(prefix))
                used += 1
                break
    if not used:
        return []
    return [
        {
            "product": row.product.name, "sku": row.product.sku,
            "unit": row.product.get_unit_display(),
            "city": row.warehouse.city, "warehouse": row.warehouse.name,
            "quantity": _number(row.quantity),
            "reserved": _number(row.reserved_quantity),
            "available": _number(row.quantity - row.reserved_quantity),
        }
        for row in rows.order_by("product__name", "warehouse__city")[:20]
    ]
