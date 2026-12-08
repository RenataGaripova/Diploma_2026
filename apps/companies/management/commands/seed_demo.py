"""
Demo data: a fictional company with three cities and every role, and a
company with one warehouse (simplified interface).

All names and phones are fictional: phones are +7 000 ... numbers, which no
operator issues. Every operation goes through the same services as the API,
so stock, reserves, journal, notifications and history agree.

    python manage.py seed_demo                 # random password, printed once
    python manage.py seed_demo --password ...  # or SMARTSTOCK_DEMO_PASSWORD
    python manage.py seed_demo --if-empty      # do nothing if demo data exists
"""

# Python modules
import os
import secrets
from datetime import timedelta
from decimal import Decimal

# Django modules
from django.contrib.auth.password_validation import validate_password
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone

# Project modules
from apps.abstracts.choices import PurchaseStatus, StockMovementType, Unit
from apps.companies.models import Company, Warehouse
from apps.inventory.models import Stock, StockMovement
from apps.products.models import Product
from apps.purchases import services as purchases
from apps.reservations import services as reservations
from apps.reservations.models import Reservation
from apps.users.models import CustomUser

Role = CustomUser.Role
DEMO_COMPANY = "ТОО «Демо Снаб»"
SMALL_COMPANY = "ИП «Один склад»"

PRODUCTS = (
    ("KB-0325", "Кабель ВВГнг 3×2,5", Unit.METER),
    ("KB-0315", "Кабель ВВГнг 3×1,5", Unit.METER),
    ("AB-0016", "Автомат ABB 16А", Unit.PIECE),
    ("AB-0025", "Автомат ABB 25А", Unit.PIECE),
    ("LG-2201", "Розетка Legrand, белая", Unit.PIECE),
    ("LG-2202", "Выключатель Legrand, белый", Unit.PIECE),
    ("LD-0009", "Лампа LED 9 Вт", Unit.PIECE),
    ("LD-0012", "Лампа LED 12 Вт", Unit.PIECE),
    ("SH-0012", "Щиток ЩРН-12", Unit.PIECE),
    ("IZ-0019", "Изолента ПВХ, синяя", Unit.PACK),
    ("GF-0020", "Гофротруба 20 мм", Unit.METER),
    ("KL-0004", "Клеммы WAGO, 4 контакта", Unit.PACK),
)

# city -> {sku: quantity}
STOCK = {
    "Алматы": {"KB-0325": 900, "KB-0315": 600, "AB-0016": 140, "AB-0025": 80,
               "LG-2201": 400, "LD-0009": 300, "LD-0012": 260, "SH-0012": 15,
               "IZ-0019": 60, "KL-0004": 45},
    "Астана": {"KB-0325": 120, "AB-0016": 30, "LG-2201": 90, "LG-2202": 70,
               "LD-0009": 40, "GF-0020": 500},
    "Караганда": {"KB-0315": 200, "SH-0012": 25, "LD-0012": 10, "IZ-0019": 8,
                  "GF-0020": 150},
}


def phone(n: int) -> str:
    """Fictional phone: +7 000 000 00 NN."""
    return f"+7000000{n:04d}"


class Command(BaseCommand):
    """Fills the database with fictional demo companies."""

    help = "Creates fictional demo companies with every role."

    def add_arguments(self, parser) -> None:
        parser.add_argument("--password", default="")
        parser.add_argument("--if-empty", action="store_true")

    def handle(self, *args, **options) -> None:
        if Company.objects.filter(name=DEMO_COMPANY).exists():
            if options["if_empty"]:
                self.stdout.write("Demo data already exists, nothing to do.")
                return
            raise CommandError("Demo data already exists.")

        password = (
            options["password"]
            or os.environ.get("SMARTSTOCK_DEMO_PASSWORD", "")
        )
        generated = not password
        if generated:
            password = secrets.token_urlsafe(12)
        validate_password(password)

        with transaction.atomic():
            people = self.create(password)

        self.stdout.write(self.style.SUCCESS("Demo data created."))
        self.stdout.write("Logins (phone):")
        for label, user in people:
            self.stdout.write(f"  {label:<38} {user.phone}")
        if generated:
            self.stdout.write(
                f"Password for all demo accounts (shown once): {password}"
            )
        else:
            self.stdout.write("Password: the one you passed.")

    def user(self, password, n, role, company=None, warehouse=None,
             first="", last="", title=""):
        if role == Role.PLATFORM_ADMIN:
            existing = CustomUser.objects.filter(
                role=Role.PLATFORM_ADMIN
            ).first()
            if existing:
                return existing
            return CustomUser.objects.create_superuser(
                phone=phone(n), first_name=first, last_name=last,
                password=password,
            )
        return CustomUser.objects.create_user(
            phone=phone(n), first_name=first, last_name=last,
            password=password, role=role, company=company,
            warehouse=warehouse, job_title=title,
        )

    def create(self, password: str) -> list[tuple[str, CustomUser]]:
        owner = self.user(password, 1, Role.PLATFORM_ADMIN,
                          first="Сервис", last="Владелец")

        company = Company.objects.create(name=DEMO_COMPANY)
        wh = {
            city: Warehouse.objects.create(
                company=company, name=name, city=city, address=address
            )
            for city, name, address in (
                ("Алматы", "Центральный", "ул. Складская, 1"),
                ("Астана", "Астана-1", "пр. Демо, 15"),
                ("Караганда", "Караганда", "ул. Пример, 7"),
            )
        }
        admin = self.user(password, 10, Role.ADMIN, company,
                          first="Алия", last="Демоева", title="Директор")
        managers = {
            "Алматы": self.user(password, 21, Role.WAREHOUSE_MANAGER,
                                company, wh["Алматы"], "Айдар", "Складов",
                                "Заведующий складом"),
            "Астана": self.user(password, 22, Role.WAREHOUSE_MANAGER,
                                company, wh["Астана"], "Ерлан", "Приёмов",
                                "Кладовщик"),
            "Караганда": self.user(password, 23, Role.WAREHOUSE_MANAGER,
                                   company, wh["Караганда"], "Сауле",
                                   "Учётова", "Кладовщик"),
        }
        sellers = {
            "Алматы": self.user(password, 31, Role.SELLER, company,
                                wh["Алматы"], "Данияр", "Продажин",
                                "Менеджер по продажам"),
            "Астана": self.user(password, 32, Role.SELLER, company,
                                wh["Астана"], "Мария", "Клиентова",
                                "Менеджер по продажам"),
            "Караганда": self.user(password, 33, Role.SELLER, company,
                                   wh["Караганда"], "Ерлан", "Заказов",
                                   "Продавец"),
        }

        products = {
            sku: Product.objects.create(
                company=company, sku=sku, name=name, unit=unit,
                created_by=admin,
            )
            for sku, name, unit in PRODUCTS
        }
        for city, items in STOCK.items():
            for sku, amount in items.items():
                StockMovement(
                    company=company, product=products[sku],
                    warehouse=wh[city], type=StockMovementType.RECEIPT,
                    quantity=Decimal(amount), comment="Начальный остаток",
                    created_by=managers[city],
                ).save()
        Stock.objects.filter(company=company, product=products["SH-0012"],
                             warehouse=wh["Алматы"]).update(min_quantity=20)
        Stock.objects.filter(company=company, product=products["IZ-0019"],
                             warehouse=wh["Караганда"]).update(min_quantity=10)
        # recent outgoing goods: lamps 12 W in Almaty run out fast
        for _ in range(6):
            StockMovement(
                company=company, product=products["LD-0012"],
                warehouse=wh["Алматы"], type=StockMovementType.WRITE_OFF,
                quantity=Decimal(-30), comment="Брак партии",
                created_by=managers["Алматы"],
            ).save()

        def reserve(seller, sku, city, amount, comment=""):
            return reservations.create_reservation(
                seller, products[sku], wh[city], Decimal(amount), comment
            )

        # pending: Astana seller asks Almaty (to approve in the demo)
        reserve(sellers["Астана"], "KB-0325", "Алматы", 120,
                "Для клиента ТОО «Пример»")
        reserve(sellers["Алматы"], "AB-0016", "Алматы", 60)
        reserve(sellers["Караганда"], "LG-2201", "Алматы", 40)
        old = reserve(sellers["Алматы"], "LD-0009", "Алматы", 50)
        Reservation.objects.filter(pk=old.pk).update(
            created_at=timezone.now() - timedelta(days=2)
        )
        # approved, waiting for shipping to Astana
        r = reserve(sellers["Астана"], "SH-0012", "Алматы", 5)
        reservations.approve(r.pk, managers["Алматы"])
        # in transit Karaganda -> Almaty
        r = reserve(sellers["Алматы"], "GF-0020", "Караганда", 40)
        reservations.approve(r.pk, managers["Караганда"])
        reservations.ship(r.pk, managers["Караганда"])
        # approved 8 days ago in Astana: the seller is asked "still needed?"
        r = reserve(sellers["Астана"], "LG-2202", "Астана", 20,
                    "Объект на Кенесары")
        reservations.approve(r.pk, managers["Астана"])
        Reservation.objects.filter(pk=r.pk).update(
            reviewed_at=timezone.now() - timedelta(days=8),
            next_reminder_at=timezone.now() - timedelta(days=1),
        )
        reservations.process_due_reminders()

        purchases.create_purchase(sellers["Астана"], Decimal(200),
                                  product=products["KL-0004"],
                                  comment="Клиент ждёт к пятнице")
        p = purchases.create_purchase(sellers["Караганда"], Decimal(30),
                                      product_name="Датчик движения IP44")
        purchases.change_status(p.pk, admin, PurchaseStatus.APPROVED)

        # one-warehouse company: no cities, transfers or delivery
        small = Company.objects.create(name=SMALL_COMPANY)
        shop = Warehouse.objects.create(company=small, name="Магазин",
                                        city="Шымкент")
        small_admin = self.user(password, 40, Role.ADMIN, small,
                                first="Гульнара", last="Малая")
        small_manager = self.user(password, 41, Role.WAREHOUSE_MANAGER,
                                  small, shop, "Бауыржан", "Полкин")
        small_seller = self.user(password, 42, Role.SELLER, small, shop,
                                 "Асель", "Касса")
        for sku, name, unit in PRODUCTS[:5]:
            product = Product.objects.create(company=small, sku=sku,
                                             name=name, unit=unit)
            StockMovement(
                company=small, product=product, warehouse=shop,
                type=StockMovementType.RECEIPT, quantity=Decimal(50),
                created_by=small_manager,
            ).save()

        return [
            ("Владелец сервиса", owner),
            (f"{DEMO_COMPANY}: администратор", admin),
            *[(f"Ответственный, {city}", user)
              for city, user in managers.items()],
            *[(f"Продавец, {city}", user) for city, user in sellers.items()],
            (f"{SMALL_COMPANY}: администратор", small_admin),
            (f"{SMALL_COMPANY}: ответственный", small_manager),
            (f"{SMALL_COMPANY}: продавец", small_seller),
        ]
