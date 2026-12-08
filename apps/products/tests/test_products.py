# Python modules
from decimal import Decimal

# Django modules
from django.test import TestCase

# Project modules
from apps.abstracts.testing import (
    Role,
    client_for,
    make_company,
    make_product,
    make_user,
    receive,
    stock_of,
)

URL = "/api/v1/products/"


class ProductTests(TestCase):
    """Catalog and receipts."""

    def setUp(self) -> None:
        self.company, wh = make_company()
        self.almaty, self.astana = wh["Алматы"], wh["Астана"]
        self.admin = make_user(Role.ADMIN, self.company)
        self.manager = make_user(
            Role.WAREHOUSE_MANAGER, self.company, self.almaty
        )
        self.seller = make_user(Role.SELLER, self.company, self.astana)
        self.product = make_product(self.company, sku="KB-1", name="Кабель")
        receive(self.product, self.almaty, 50, self.manager)

    def test_every_employee_sees_stock_of_all_warehouses(self):
        for user in (self.admin, self.manager, self.seller):
            data = client_for(user).get(URL).data
            self.assertEqual(data["count"], 1)
            item = data["results"][0]
            self.assertEqual(Decimal(item["total_available"]), 50)

    def test_search_by_cyrillic_name_and_sku(self):
        make_product(self.company, sku="LMP-9", name="Лампа қызыл")
        client = client_for(self.seller)
        self.assertEqual(client.get(URL, {"search": "қызыл"}).data["count"], 1)
        self.assertEqual(client.get(URL, {"search": "kb-"}).data["count"], 1)

    def test_admin_and_manager_add_products_seller_can_not(self):
        for index, user in enumerate((self.admin, self.manager)):
            response = client_for(user).post(URL, {
                "sku": f"NEW-{index}", "name": "Розетка", "unit": "pcs"
            }, format="json")
            self.assertEqual(response.status_code, 201, response.data)
        response = client_for(self.seller).post(URL, {
            "sku": "NEW-9", "name": "Розетка"
        }, format="json")
        self.assertEqual(response.status_code, 403)

    def test_sku_unique_inside_company(self):
        response = client_for(self.admin).post(URL, {
            "sku": "KB-1", "name": "Дубль"
        }, format="json")
        self.assertEqual(response.status_code, 400)
        other, _ = make_company(name="Другая")
        other_admin = make_user(Role.ADMIN, other)
        response = client_for(other_admin).post(URL, {
            "sku": "KB-1", "name": "Можно"
        }, format="json")
        self.assertEqual(response.status_code, 201)

    def test_receipt_only_by_manager_to_own_warehouse(self):
        url = f"{URL}{self.product.pk}/stock/"
        body = {"warehouse": self.almaty.pk, "quantity": "5.5"}
        response = client_for(self.manager).post(url, body, format="json")
        self.assertEqual(response.status_code, 201, response.data)
        self.assertEqual(stock_of(self.product, self.almaty)[0],
                         Decimal("55.5"))
        response = client_for(self.manager).post(
            url, {"warehouse": self.astana.pk, "quantity": "1"}, format="json"
        )
        self.assertEqual(response.status_code, 400)
        for user in (self.admin, self.seller):
            self.assertEqual(
                client_for(user).post(url, body, format="json").status_code,
                403,
            )
        for bad in ("0", "-1", "", "много"):
            response = client_for(self.manager).post(
                url, {"warehouse": self.almaty.pk, "quantity": bad},
                format="json",
            )
            self.assertEqual(response.status_code, 400, bad)
