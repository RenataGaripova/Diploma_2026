# Python modules
from decimal import Decimal
from io import BytesIO

# Django modules
from django.test import TestCase
from openpyxl import load_workbook

# Project modules
from apps.abstracts.testing import (
    Role,
    client_for,
    make_company,
    make_product,
    make_user,
    receive,
)
from apps.reservations import services

URL = "/api/v1/stock/export/"
HEADER = [
    "Товар", "Артикул", "Склад", "Город",
    "На складе", "В резерве", "Доступно",
]


class StockExportTests(TestCase):
    """Excel file with the stock of all company warehouses, admin only."""

    def setUp(self) -> None:
        self.company, wh = make_company()
        self.almaty, self.astana = wh["Алматы"], wh["Астана"]
        self.admin = make_user(Role.ADMIN, self.company)
        self.manager = make_user(
            Role.WAREHOUSE_MANAGER, self.company, self.almaty
        )
        self.astana_manager = make_user(
            Role.WAREHOUSE_MANAGER, self.company, self.astana
        )
        self.seller = make_user(Role.SELLER, self.company, self.astana)
        self.cable = make_product(self.company, "CAB-1", "Кабель ВВГ")
        self.formula = make_product(self.company, "=1+1", "=HYPERLINK(\"x\")")
        receive(self.cable, self.almaty, 40, self.manager)
        receive(self.cable, self.astana, Decimal("2.5"), self.astana_manager)
        receive(self.formula, self.almaty, 3, self.manager)
        reservation = services.create_reservation(
            self.seller, self.cable, self.almaty, Decimal(10)
        )
        services.approve(reservation.pk, self.manager)

        other, other_wh = make_company("ТОО «Чужая»", ("Шымкент",))
        other_manager = make_user(
            Role.WAREHOUSE_MANAGER, other, other_wh["Шымкент"]
        )
        receive(
            make_product(other, "SECRET-1", "Чужой товар"),
            other_wh["Шымкент"], 99, other_manager,
        )

    def rows(self, response) -> list[list]:
        sheet = load_workbook(BytesIO(response.content)).active
        self.assertEqual(sheet.title, "Остатки")
        return [list(row) for row in sheet.iter_rows(values_only=True)]

    def test_admin_downloads_company_stock(self):
        response = client_for(self.admin).get(URL)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response["Content-Type"],
            "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        )
        self.assertRegex(
            response["Content-Disposition"],
            r'^attachment; filename="ostatki-\d{4}-\d{2}-\d{2}\.xlsx"$',
        )
        rows = self.rows(response)
        self.assertEqual(rows[0], HEADER)
        self.assertIn(
            ["Кабель ВВГ", "CAB-1", "Склад Алматы", "Алматы", 40, 10, 30],
            rows,
        )
        self.assertIn(
            ["Кабель ВВГ", "CAB-1", "Склад Астана", "Астана", 2.5, 0, 2.5],
            rows,
        )
        self.assertEqual(len(rows), 4)

    def test_only_own_company(self):
        content = str(self.rows(client_for(self.admin).get(URL)))
        self.assertNotIn("SECRET-1", content)
        self.assertNotIn("Шымкент", content)

    def test_text_is_never_a_formula(self):
        sheet = load_workbook(
            BytesIO(client_for(self.admin).get(URL).content)
        ).active
        cells = [
            cell for row in sheet.iter_rows() for cell in row
            if str(cell.value).startswith("=")
        ]
        self.assertEqual(len(cells), 2)
        for cell in cells:
            self.assertEqual(cell.data_type, "s", cell.coordinate)

    def test_control_characters_do_not_break_the_file(self):
        # Pasted from other programs: Excel forbids these characters.
        make_product(self.company, "BLT\x0b-8", "Болт\x01М8")
        receive(
            self.company.products.get(sku="BLT\x0b-8"), self.almaty, 5,
            self.manager,
        )
        response = client_for(self.admin).get(URL)
        self.assertEqual(response.status_code, 200)
        self.assertIn(
            ["БолтМ8", "BLT-8", "Склад Алматы", "Алматы", 5, 0, 5],
            self.rows(response),
        )

    def test_other_roles_are_refused(self):
        for user in (self.manager, self.seller, make_user(Role.PLATFORM_ADMIN)):
            with self.subTest(role=user.role):
                self.assertEqual(client_for(user).get(URL).status_code, 403)
        self.assertEqual(client_for(None).get(URL).status_code, 401)
