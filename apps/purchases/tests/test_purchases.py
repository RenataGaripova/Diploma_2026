# Django modules
from django.test import TestCase

# Project modules
from apps.abstracts.choices import NotificationType
from apps.abstracts.testing import (
    Role,
    client_for,
    make_company,
    make_product,
    make_user,
    stock_of,
)
from apps.notifications.models import Notification

URL = "/api/v1/purchase-requests/"


class PurchaseTests(TestCase):
    """Process 5 of the spec."""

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

    def create(self, **body):
        return client_for(self.seller).post(URL, body, format="json")

    def status(self, user, pk, status, comment=""):
        return client_for(user).post(f"{URL}{pk}/status/",
                                     {"status": status, "comment": comment},
                                     format="json")

    def test_full_flow_with_notifications(self):
        response = self.create(product=self.product.pk, quantity="12")
        self.assertEqual(response.status_code, 201, response.data)
        pk = response.data["id"]
        self.assertEqual(response.data["destination_warehouse"]["id"],
                         self.almaty.pk)
        for user in (self.admin, self.manager):
            self.assertTrue(Notification.objects.filter(
                user=user, type=NotificationType.PURCHASE_NEW).exists())
        self.assertFalse(Notification.objects.filter(
            user=self.astana_manager).exists())

        for user, status in ((self.manager, "approved"),
                             (self.admin, "ordered"),
                             (self.manager, "received")):
            response = self.status(user, pk, status)
            self.assertEqual(response.status_code, 200, response.data)
            self.assertEqual(response.data["status"], status)
        self.assertEqual(Notification.objects.filter(
            user=self.seller, type=NotificationType.PURCHASE_STATUS
        ).count(), 3)
        # "received" does not change stock by itself
        self.assertEqual(stock_of(self.product, self.almaty)[0], 0)

    def test_free_text_product(self):
        response = self.create(product_name="  Новый кабель  ", quantity="1")
        self.assertEqual(response.status_code, 201, response.data)
        self.assertEqual(response.data["display_name"], "Новый кабель")
        self.assertEqual(self.create(quantity="1").status_code, 400)

    def test_transitions_and_warehouse_rules(self):
        pk = self.create(product=self.product.pk, quantity="1").data["id"]
        self.assertEqual(self.status(self.manager, pk, "received")
                         .status_code, 409)
        self.assertEqual(self.status(self.astana_manager, pk, "approved")
                         .status_code, 404)
        self.assertEqual(self.status(self.admin, pk, "rejected", "Нет бюджета")
                         .status_code, 200)
        self.assertEqual(self.status(self.admin, pk, "approved")
                         .status_code, 409)

    def test_who_sees_what(self):
        pk = self.create(product=self.product.pk, quantity="1").data["id"]
        other_seller = make_user(Role.SELLER, self.company, self.almaty)
        self.assertEqual(client_for(other_seller).get(URL).data["count"], 0)
        self.assertEqual(client_for(self.astana_manager).get(URL)
                         .data["count"], 0)
        for user in (self.admin, self.manager, self.seller):
            self.assertEqual(client_for(user).get(URL).data["results"][0]
                             ["id"], pk)
        data = client_for(self.seller).get(f"{URL}{pk}/").data
        self.assertEqual(data["next_statuses"], [])
        data = client_for(self.manager).get(f"{URL}{pk}/").data
        self.assertEqual(data["next_statuses"],
                         ["approved", "rejected", "cancelled"])
