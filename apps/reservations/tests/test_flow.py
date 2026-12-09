# Python modules
from decimal import Decimal

# Django modules
from django.test import TestCase

# Project modules
from apps.abstracts.choices import (
    DeliveryStatus,
    NotificationType,
    ReservationStatus,
    StockMovementType,
)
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
from apps.inventory.models import StockMovement
from apps.notifications.models import Notification
from apps.reservations.models import Reservation

URL = "/api/v1/reservations/"


class ReservationFlowTests(TestCase):
    """Process 2 and 3 of the spec: reserve, approve, ship, receive, close."""

    def setUp(self) -> None:
        self.company, wh = make_company(cities=("Алматы", "Астана"))
        self.almaty, self.astana = wh["Алматы"], wh["Астана"]
        self.almaty_manager = make_user(
            Role.WAREHOUSE_MANAGER, self.company, self.almaty
        )
        self.astana_manager = make_user(
            Role.WAREHOUSE_MANAGER, self.company, self.astana
        )
        self.seller = make_user(Role.SELLER, self.company, self.astana)
        self.almaty_seller = make_user(Role.SELLER, self.company, self.almaty)
        self.product = make_product(self.company)
        receive(self.product, self.almaty, 100, self.almaty_manager)

    def tearDown(self) -> None:
        check_reserve_invariant(self, self.company)

    def request(self, user, quantity="30", source=None):
        response = client_for(user).post(URL, {
            "product": self.product.pk,
            "source_warehouse": (source or self.almaty).pk,
            "quantity": quantity,
            "comment": "Для клиента Ә. Қасымов",
        }, format="json")
        return response

    def act(self, user, reservation_id, action, data=None):
        return client_for(user).post(
            f"{URL}{reservation_id}/{action}/", data or {}, format="json"
        )

    def test_full_inter_city_flow_keeps_numbers_right(self):
        """Astana seller ← Almaty goods: every step changes the right numbers."""
        response = self.request(self.seller)
        self.assertEqual(response.status_code, 201, response.data)
        rid = response.data["id"]
        self.assertEqual(response.data["status"], "pending")
        self.assertEqual(response.data["delivery_status"], "pending")
        self.assertEqual(response.data["destination_warehouse"]["id"],
                         self.astana.pk)
        self.assertTrue(Notification.objects.filter(
            user=self.almaty_manager, type=NotificationType.RESERVATION_NEW
        ).exists())
        self.assertEqual(stock_of(self.product, self.almaty),
                         (Decimal(100), Decimal(0)))

        # the Almaty manager sees the free stock and may approve
        detail = client_for(self.almaty_manager).get(f"{URL}{rid}/").data
        self.assertEqual(Decimal(detail["source_available"]), 100)
        self.assertEqual(detail["actions"], ["approve", "reject"])

        response = self.act(self.almaty_manager, rid, "approve")
        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(stock_of(self.product, self.almaty),
                         (Decimal(100), Decimal(30)))
        self.assertTrue(Notification.objects.filter(
            user=self.seller, type=NotificationType.RESERVATION_APPROVED
        ).exists())

        # receiving before shipping is explained, not "processed by someone"
        response = self.act(self.astana_manager, rid, "receive")
        self.assertEqual(response.status_code, 409)
        self.assertIn("not been shipped", response.data["detail"])

        # the Astana manager can not ship goods of Almaty
        response = self.act(self.astana_manager, rid, "ship")
        self.assertEqual(response.status_code, 403)

        response = self.act(self.almaty_manager, rid, "ship")
        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(response.data["delivery_status"], "in_transit")
        self.assertEqual(stock_of(self.product, self.almaty),
                         (Decimal(70), Decimal(0)))
        self.assertEqual(stock_of(self.product, self.astana),
                         (Decimal(0), Decimal(0)))
        self.assertTrue(Notification.objects.filter(
            user=self.astana_manager, type=NotificationType.RESERVATION_SHIPPED
        ).exists())

        # in transit: nobody may release or write off
        for manager in (self.almaty_manager, self.astana_manager):
            for action in ("release", "write-off"):
                response = self.act(manager, rid, action)
                self.assertEqual(response.status_code, 400)
                self.assertIn("way", response.data["detail"])

        response = self.act(self.astana_manager, rid, "receive")
        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(response.data["delivery_status"], "delivered")
        self.assertEqual(stock_of(self.product, self.astana),
                         (Decimal(30), Decimal(30)))

        # the goods left the Astana warehouse
        response = self.act(self.astana_manager, rid, "write-off",
                            {"comment": "Отгружено клиенту"})
        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(response.data["status"], "written_off")
        self.assertEqual(stock_of(self.product, self.astana),
                         (Decimal(0), Decimal(0)))
        self.assertEqual(
            list(StockMovement.objects.filter(product=self.product)
                 .order_by("pk").values_list("type", flat=True)),
            [StockMovementType.RECEIPT, StockMovementType.TRANSFER_OUT,
             StockMovementType.TRANSFER_IN,
             StockMovementType.RESERVATION_WRITE_OFF],
        )

    def test_own_warehouse_reservation_needs_no_delivery(self):
        response = self.request(self.almaty_seller, quantity="10")
        self.assertEqual(response.data["delivery_status"], "not_needed")
        rid = response.data["id"]
        self.act(self.almaty_manager, rid, "approve")
        response = self.act(self.almaty_manager, rid, "ship")
        self.assertEqual(response.status_code, 409)
        response = self.act(self.almaty_manager, rid, "release")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["status"], "cancelled")
        self.assertEqual(stock_of(self.product, self.almaty),
                         (Decimal(100), Decimal(0)))

    def test_can_not_approve_more_than_available(self):
        first = self.request(self.seller, quantity="80").data["id"]
        second = self.request(self.almaty_seller, quantity="30").data["id"]
        self.assertEqual(self.act(self.almaty_manager, first, "approve")
                         .status_code, 200)
        response = self.act(self.almaty_manager, second, "approve")
        self.assertEqual(response.status_code, 400)
        self.assertIn("20", response.data["detail"])
        self.assertEqual(Reservation.objects.get(pk=second).status, "pending")
        self.assertEqual(stock_of(self.product, self.almaty),
                         (Decimal(100), Decimal(80)))

    def test_double_approve_gives_conflict(self):
        rid = self.request(self.seller).data["id"]
        self.assertEqual(self.act(self.almaty_manager, rid, "approve")
                         .status_code, 200)
        self.assertEqual(self.act(self.almaty_manager, rid, "approve")
                         .status_code, 409)
        self.assertEqual(stock_of(self.product, self.almaty)[1], Decimal(30))

    def test_reject_with_reason_notifies_seller(self):
        rid = self.request(self.seller).data["id"]
        response = self.act(self.almaty_manager, rid, "reject",
                            {"comment": "Брак партии"})
        self.assertEqual(response.data["status"], "rejected")
        note = Notification.objects.get(
            user=self.seller, type=NotificationType.RESERVATION_REJECTED
        )
        self.assertIn("Брак партии", note.message)
        self.assertEqual(stock_of(self.product, self.almaty)[1], Decimal(0))

    def test_released_goods_are_available_again(self):
        rid = self.request(self.seller, quantity="100").data["id"]
        self.act(self.almaty_manager, rid, "approve")
        other = self.request(self.almaty_seller, quantity="1").data["id"]
        self.assertEqual(self.act(self.almaty_manager, other, "approve")
                         .status_code, 400)
        self.assertEqual(self.act(self.almaty_manager, rid, "release")
                         .status_code, 200)
        self.assertEqual(self.act(self.almaty_manager, other, "approve")
                         .status_code, 200)

    def test_seller_sees_only_own_reservations(self):
        mine = self.request(self.seller).data["id"]
        self.request(self.almaty_seller)
        ids = [r["id"] for r in client_for(self.seller).get(URL).data["results"]]
        self.assertEqual(ids, [mine])

    def test_manager_review_box(self):
        rid = self.request(self.seller).data["id"]
        almaty = client_for(self.almaty_manager).get(URL, {"box": "review"})
        astana = client_for(self.astana_manager).get(URL, {"box": "review"})
        self.assertEqual([r["id"] for r in almaty.data["results"]], [rid])
        self.assertEqual(astana.data["results"], [])

    def test_deactivated_product_can_not_be_reserved(self):
        self.product.is_active = False
        self.product.save()
        response = self.request(self.seller)
        self.assertEqual(response.status_code, 400)

    def test_zero_and_negative_quantity_refused(self):
        for quantity in ("0", "-5", "abc", "1e40"):
            self.assertEqual(self.request(self.seller, quantity=quantity)
                             .status_code, 400, quantity)

    def test_write_off_before_shipping_is_allowed_at_source(self):
        rid = self.request(self.seller).data["id"]
        self.act(self.almaty_manager, rid, "approve")
        response = self.act(self.almaty_manager, rid, "write-off")
        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(stock_of(self.product, self.almaty),
                         (Decimal(70), Decimal(0)))
        self.assertEqual(
            Reservation.objects.get(pk=rid).delivery_status,
            DeliveryStatus.PENDING,
        )
