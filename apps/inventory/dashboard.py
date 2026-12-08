"""Numbers for the home page of each role."""

# Python modules
from decimal import Decimal
from typing import Any

# Django + DRF modules
from django.db.models import Count, DecimalField, F, Q, Sum, Value
from django.db.models.functions import Coalesce
from drf_spectacular.utils import OpenApiResponse, extend_schema
from rest_framework.request import Request as DRFRequest
from rest_framework.response import Response as DRFResponse
from rest_framework.views import APIView

# Project modules
from apps.abstracts.choices import (
    DeliveryStatus,
    PurchaseStatus,
    ReservationStatus,
)
from apps.abstracts.models import QUANTITY_DECIMAL_PLACES, QUANTITY_MAX_DIGITS
from apps.companies.models import Warehouse
from apps.inventory.helpers import company_stock
from apps.purchases.models import PurchaseRequest
from apps.reservations.models import Reservation
from apps.users.models import CustomUser
from apps.users.permissions import IsCompanyEmployee

Role = CustomUser.Role
OPEN_PURCHASE = (
    PurchaseStatus.PENDING, PurchaseStatus.APPROVED, PurchaseStatus.ORDERED
)
ZERO = Value(
    Decimal("0"),
    output_field=DecimalField(
        max_digits=QUANTITY_MAX_DIGITS, decimal_places=QUANTITY_DECIMAL_PLACES
    ),
)


def stock_totals(rows) -> dict[str, Any]:
    """Positions in stock and quantity sums."""
    totals = rows.aggregate(
        positions=Count("pk", filter=Q(quantity__gt=0)),
        quantity=Coalesce(Sum("quantity"), ZERO),
        reserved=Coalesce(Sum("reserved_quantity"), ZERO),
        low=Count("pk", filter=Q(is_low=True)),
    )
    totals["available"] = totals["quantity"] - totals["reserved"]
    return totals


def manager_dashboard(request: DRFRequest) -> dict[str, Any]:
    user: CustomUser = request.user
    wh = user.warehouse_id
    reservations = Reservation.objects.filter(company_id=user.company_id)
    approved = reservations.filter(status=ReservationStatus.APPROVED)
    return {
        "stock": stock_totals(company_stock(request).filter(warehouse_id=wh)),
        "pending_reservations": reservations.filter(
            status=ReservationStatus.PENDING, source_warehouse_id=wh
        ).count(),
        "to_ship": approved.filter(
            source_warehouse_id=wh, delivery_status=DeliveryStatus.PENDING
        ).count(),
        "to_receive": approved.filter(
            destination_warehouse_id=wh,
            delivery_status=DeliveryStatus.IN_TRANSIT,
        ).count(),
        "open_purchases": PurchaseRequest.objects.filter(
            company_id=user.company_id, destination_warehouse_id=wh,
            status__in=OPEN_PURCHASE,
        ).count(),
    }


def admin_dashboard(request: DRFRequest) -> dict[str, Any]:
    user: CustomUser = request.user
    rows = company_stock(request)
    warehouses = []
    for warehouse in Warehouse.objects.filter(
        company_id=user.company_id, is_active=True
    ).order_by("city", "name"):
        warehouses.append({
            "id": warehouse.pk, "name": warehouse.name,
            "city": warehouse.city,
            **stock_totals(rows.filter(warehouse=warehouse)),
        })
    reservations = Reservation.objects.filter(company_id=user.company_id)
    return {
        "stock": stock_totals(rows),
        "warehouses": warehouses,
        "pending_reservations": reservations.filter(
            status=ReservationStatus.PENDING
        ).count(),
        "approved_reservations": reservations.filter(
            status=ReservationStatus.APPROVED
        ).count(),
        "in_transit": reservations.filter(
            status=ReservationStatus.APPROVED,
            delivery_status=DeliveryStatus.IN_TRANSIT,
        ).count(),
        "open_purchases": PurchaseRequest.objects.filter(
            company_id=user.company_id, status__in=OPEN_PURCHASE
        ).count(),
        "employees": CustomUser.objects.filter(
            company_id=user.company_id, is_active=True
        ).count(),
    }


def seller_dashboard(request: DRFRequest) -> dict[str, Any]:
    user: CustomUser = request.user
    mine = Reservation.objects.filter(requested_by=user)
    return {
        "pending": mine.filter(status=ReservationStatus.PENDING).count(),
        "approved": mine.filter(status=ReservationStatus.APPROVED).count(),
        "in_transit": mine.filter(
            status=ReservationStatus.APPROVED,
            delivery_status=DeliveryStatus.IN_TRANSIT,
        ).count(),
        "awaiting_answer": mine.filter(
            pk__in=Reservation.objects.awaiting_answer().values("pk")
        ).count(),
        "open_purchases": PurchaseRequest.objects.filter(
            requested_by=user, status__in=OPEN_PURCHASE
        ).count(),
    }


class DashboardView(APIView):
    """Home page numbers for the logged-in employee's role."""

    permission_classes = (IsCompanyEmployee,)

    @extend_schema(
        summary="Home page numbers for my role",
        responses={200: OpenApiResponse(description="Role-specific numbers")},
    )
    def get(self, request: DRFRequest) -> DRFResponse:
        builders = {
            Role.WAREHOUSE_MANAGER: manager_dashboard,
            Role.ADMIN: admin_dashboard,
            Role.SELLER: seller_dashboard,
        }
        data = builders[request.user.role](request)
        return DRFResponse({"role": request.user.role, **data})
