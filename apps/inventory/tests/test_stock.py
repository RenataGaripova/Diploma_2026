# Python modules
from decimal import Decimal

# Django modules
from django.test import TestCase

# Project modules
from apps.abstracts.testing import (
    Role,
    check_reserve_invariant,
    client_for,
    make_company,
    make_product,
    make_user,
    receive,
    stock_of,
)
from apps.history.models import History
from apps.reservations import services


class StockOperationTests(TestCase):
    """Corrections, defect write-offs, minimum level, journal, dashboard."""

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
        self.seller = make_user(Role.SELLER, self.company, self.almaty)
        self.product = make_product(self.company)
        receive(self.product, self.almaty, 40, self.manager)
        reservation = services.create_reservation(
            self.seller, self.product, self.almaty, Decimal(10)
        )
        services.approve(reservation.pk, self.manager)

    def tearDown(self) -> None:
        check_reserve_invariant(self, self.company)

    def post(self, user, path, body):
        return client_for(user).post(f"/api/v1/stock/{path}/", body,
                                     format="json")

    def test_adjust_after_count(self):
        response = self.post(self.manager, "adjust", {
            "product": self.product.pk, "quantity": "37",
            "comment": "Инвентаризация",
        })
        self.assertEqual(response.status_code, 201, response.data)
        self.assertEqual(Decimal(response.data["available_quantity"]), 27)
        self.assertEqual(stock_of(self.product, self.almaty),
                         (Decimal(37), Decimal(10)))
        self.assertTrue(History.objects.filter(
            event="stock_adjusted", product=self.product
        ).exists())

    def test_adjust_can_not_go_below_reserved_or_negative(self):
        for quantity in ("9", "-1"):
            response = self.post(self.manager, "adjust", {
                "product": self.product.pk, "quantity": quantity,
                "comment": "x",
            })
            self.assertEqual(response.status_code, 400, quantity)
        response = self.post(self.manager, "adjust", {
            "product": self.product.pk, "quantity": "40", "comment": "same",
        })
        self.assertEqual(response.status_code, 400)
        self.assertEqual(stock_of(self.product, self.almaty)[0], Decimal(40))

    def test_comment_required(self):
        response = self.post(self.manager, "adjust", {
            "product": self.product.pk, "quantity": "39", "comment": "",
        })
        self.assertEqual(response.status_code, 400)

    def test_write_off_only_available(self):
        response = self.post(self.manager, "write-off", {
            "product": self.product.pk, "quantity": "31", "comment": "Брак",
        })
        self.assertEqual(response.status_code, 400)
        self.assertIn("30", response.data["detail"])
        response = self.post(self.manager, "write-off", {
            "product": self.product.pk, "quantity": "30", "comment": "Брак",
        })
        self.assertEqual(response.status_code, 201, response.data)
        self.assertEqual(stock_of(self.product, self.almaty),
                         (Decimal(10), Decimal(10)))

    def test_manager_works_only_with_own_warehouse(self):
        # Astana manager has no stock of this product: nothing to write off
        response = self.post(self.astana_manager, "write-off", {
            "product": self.product.pk, "quantity": "1", "comment": "x",
        })
        self.assertEqual(response.status_code, 400)
        self.assertEqual(stock_of(self.product, self.almaty)[0], Decimal(40))

    def test_min_level_marks_low_stock(self):
        response = self.post(self.manager, "min-level", {
            "product": self.product.pk, "min_quantity": "30",
        })
        self.assertEqual(response.status_code, 200, response.data)
        self.assertTrue(response.data["is_low"])
        low = client_for(self.seller).get("/api/v1/stock/", {"low": "true"})
        self.assertEqual(low.data["count"], 1)
        response = self.post(self.manager, "min-level", {
            "product": self.product.pk, "min_quantity": None,
        })
        self.assertFalse(response.data["is_low"])

    def test_stock_list_and_filters(self):
        client = client_for(self.seller)
        data = client.get("/api/v1/stock/").data
        self.assertEqual(data["count"], 1)
        row = data["results"][0]
        self.assertEqual(row["warehouse"]["city"], "Алматы")
        self.assertEqual(Decimal(row["available_quantity"]), 30)
        self.assertEqual(
            client.get("/api/v1/stock/", {"warehouse": self.astana.pk})
            .data["count"], 0,
        )

    def test_journal_manager_own_warehouse_admin_all(self):
        receive(self.product, self.astana, 5, self.astana_manager)
        mine = client_for(self.manager).get("/api/v1/movements/").data
        self.assertTrue(all(m["warehouse"]["id"] == self.almaty.pk
                            for m in mine["results"]))
        self.assertEqual(mine["count"], 1)
        everything = client_for(self.admin).get("/api/v1/movements/").data
        self.assertEqual(everything["count"], 2)
        by_type = client_for(self.admin).get(
            "/api/v1/movements/", {"type": "receipt",
                                   "warehouse": self.astana.pk}
        ).data
        self.assertEqual(by_type["count"], 1)
        self.assertEqual(
            client_for(self.admin).get("/api/v1/movements/", {
                "date_from": "2026-12-10", "date_to": "2026-12-01"
            }).status_code, 400,
        )

    def test_dashboards_by_role(self):
        manager = client_for(self.manager).get("/api/v1/dashboard/").data
        self.assertEqual(manager["role"], "warehouse_manager")
        self.assertEqual(Decimal(manager["stock"]["reserved"]), 10)
        self.assertEqual(Decimal(manager["stock"]["available"]), 30)
        admin = client_for(self.admin).get("/api/v1/dashboard/").data
        self.assertEqual(len(admin["warehouses"]), 2)
        self.assertEqual(admin["approved_reservations"], 1)
        seller = client_for(self.seller).get("/api/v1/dashboard/").data
        self.assertEqual(seller["approved"], 1)
