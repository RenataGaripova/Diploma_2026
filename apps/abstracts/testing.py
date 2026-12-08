"""
Helpers for tests: build companies, employees, products and stock quickly.

Phones are generated, passwords are the same test value everywhere.
Nothing here is used by the running application.
"""

# Python modules
from decimal import Decimal
from itertools import count
from typing import Any, Optional

# Django + DRF modules
from django.db import transaction
from django.db.models import Sum
from rest_framework.test import APIClient

# Project modules
from apps.abstracts.choices import (
    DeliveryStatus,
    ReservationStatus,
    StockMovementType,
)
from apps.companies.models import Company, Warehouse
from apps.inventory.models import Stock, StockMovement
from apps.products.models import Product
from apps.reservations.models import Reservation
from apps.users.models import CustomUser

Role = CustomUser.Role
TEST_PASSWORD = "Test-Pass-2026!"
_phones = count(7000000001)


def next_phone() -> str:
    """Unique phone number in +7XXXXXXXXXX format."""
    return f"+7{next(_phones):010d}"[:12]


def make_company(
    name: str = "ТОО «Тест»", cities: tuple[str, ...] = ("Алматы", "Астана")
) -> tuple[Company, dict[str, Warehouse]]:
    """Company with one warehouse per city."""
    company = Company.objects.create(name=name)
    warehouses = {
        city: Warehouse.objects.create(
            company=company, name=f"Склад {city}", city=city
        )
        for city in cities
    }
    return company, warehouses


def make_user(
    role: str,
    company: Optional[Company] = None,
    warehouse: Optional[Warehouse] = None,
    **kwargs: Any,
) -> CustomUser:
    """Employee with the test password."""
    if role == Role.PLATFORM_ADMIN:
        return CustomUser.objects.create_superuser(
            phone=next_phone(), first_name="Владелец", last_name="Сервиса",
            password=TEST_PASSWORD,
        )
    return CustomUser.objects.create_user(
        phone=kwargs.pop("phone", None) or next_phone(),
        first_name=kwargs.pop("first_name", "Имя"),
        last_name=kwargs.pop("last_name", role.title()),
        password=TEST_PASSWORD,
        role=role,
        company=company,
        warehouse=warehouse,
        **kwargs,
    )


def make_product(
    company: Company, sku: str = "SKU-1", name: str = "Кабель ВВГ", **kwargs
) -> Product:
    """Active product of the company."""
    return Product.objects.create(company=company, sku=sku, name=name, **kwargs)


def receive(
    product: Product,
    warehouse: Warehouse,
    quantity: Decimal | int | str,
    user: CustomUser,
) -> StockMovement:
    """Receipt of goods: the journal changes the stock."""
    movement = StockMovement(
        company_id=product.company_id,
        product=product,
        warehouse=warehouse,
        type=StockMovementType.RECEIPT,
        quantity=Decimal(str(quantity)),
        created_by=user,
    )
    with transaction.atomic():
        movement.save()
    return movement


def stock_of(product: Product, warehouse: Warehouse) -> tuple[Decimal, Decimal]:
    """(quantity, reserved) of the product in the warehouse, zeros if none."""
    stock = Stock.objects.filter(product=product, warehouse=warehouse).first()
    if stock is None:
        return Decimal("0"), Decimal("0")
    return stock.quantity, stock.reserved_quantity


def client_for(user: Optional[CustomUser]) -> APIClient:
    """API client authenticated as the user (anonymous for None)."""
    client = APIClient()
    if user is not None:
        client.force_authenticate(user=user)
    return client


def check_reserve_invariant(test: Any, company: Company) -> None:
    """
    Every stock row's reserved quantity equals the sum of approved
    reservations whose goods are in that warehouse now, and the journal
    adds up to the physical quantity.
    """
    for stock in Stock.objects.filter(company=company):
        held = Reservation.objects.filter(
            product_id=stock.product_id,
            status=ReservationStatus.APPROVED,
        )
        expected = sum(
            (
                r.quantity
                for r in held
                if r.delivery_status != DeliveryStatus.IN_TRANSIT
                and r.current_warehouse_id == stock.warehouse_id
            ),
            Decimal("0"),
        )
        test.assertEqual(
            stock.reserved_quantity, expected,
            f"reserved of {stock} must be {expected}",
        )
        journal = StockMovement.objects.filter(
            product_id=stock.product_id, warehouse_id=stock.warehouse_id
        ).aggregate(total=Sum("quantity"))["total"] or Decimal("0")
        test.assertEqual(
            stock.quantity, journal, f"journal of {stock} must add up"
        )
