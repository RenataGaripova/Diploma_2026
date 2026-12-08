# Python modules
from datetime import timedelta
from decimal import Decimal
from unittest import mock

# Django modules
from django.core.cache import cache
from django.core.management import call_command
from django.test import TestCase, override_settings, tag
from django.utils import timezone
from rest_framework.test import APIClient

# Project modules
from apps.abstracts.choices import NotificationType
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
from apps.notifications.models import Notification
from apps.reservations import services
from apps.reservations.models import Reservation

URL = "/api/v1/reservations/"
DAY = timedelta(days=1)


@tag("reminders")
class ReminderTests(TestCase):
    """Process 4 of the spec: "is the product still needed?"."""

    def setUp(self) -> None:
        cache.clear()
        self.company, wh = make_company()
        self.almaty, self.astana = wh["Алматы"], wh["Астана"]
        self.manager = make_user(
            Role.WAREHOUSE_MANAGER, self.company, self.almaty
        )
        self.astana_manager = make_user(
            Role.WAREHOUSE_MANAGER, self.company, self.astana
        )
        self.seller = make_user(Role.SELLER, self.company, self.almaty)
        self.product = make_product(self.company)
        receive(self.product, self.almaty, 50, self.manager)
        self.reservation = services.create_reservation(
            self.seller, self.product, self.almaty, Decimal(20)
        )
        services.approve(self.reservation.pk, self.manager)
        self.approved_at = Reservation.objects.get(
            pk=self.reservation.pk
        ).reviewed_at

    def tearDown(self) -> None:
        check_reserve_invariant(self, self.company)

    def reminders(self) -> int:
        return Notification.objects.filter(
            user=self.seller, type=NotificationType.RESERVATION_REMINDER
        ).count()

    def run_at(self, moment) -> int:
        return services.process_due_reminders(now=moment)

    def answer(self, still_needed: bool):
        return client_for(self.seller).post(
            f"{URL}{self.reservation.pk}/answer/",
            {"still_needed": still_needed}, format="json",
        )

    def test_no_question_before_7_days(self):
        self.assertEqual(self.run_at(self.approved_at + 6 * DAY), 0)
        self.assertEqual(self.reminders(), 0)
        self.assertEqual(self.answer(True).status_code, 409)

    def test_after_7_days_seller_is_asked(self):
        self.assertEqual(self.run_at(self.approved_at + 7 * DAY), 1)
        self.assertEqual(self.reminders(), 1)
        data = client_for(self.seller).get(
            f"{URL}{self.reservation.pk}/"
        ).data
        self.assertTrue(data["is_awaiting_answer"])
        self.assertIn("answer", data["actions"])
        attention = client_for(self.seller).get(URL, {"box": "attention"})
        self.assertEqual(
            [r["id"] for r in attention.data["results"]],
            [self.reservation.pk],
        )

    def test_yes_starts_a_new_week(self):
        asked = self.approved_at + 7 * DAY
        self.run_at(asked)
        with mock.patch("django.utils.timezone.now", return_value=asked):
            response = self.answer(True)
        self.assertEqual(response.status_code, 200, response.data)
        self.assertFalse(response.data["is_awaiting_answer"])
        self.assertEqual(self.run_at(asked + 6 * DAY), 0)
        self.assertEqual(self.run_at(asked + 7 * DAY), 1)
        self.assertEqual(self.reminders(), 2)
        self.assertEqual(stock_of(self.product, self.almaty)[1], Decimal(20))

    def test_no_frees_the_goods(self):
        self.run_at(self.approved_at + 7 * DAY)
        response = self.answer(False)
        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(response.data["status"], "cancelled")
        self.assertEqual(stock_of(self.product, self.almaty),
                         (Decimal(50), Decimal(0)))
        self.assertTrue(Notification.objects.filter(
            user=self.manager, type=NotificationType.RESERVATION_CANCELLED
        ).exists())
        # no more reminders for a closed reservation
        self.assertEqual(self.run_at(self.approved_at + 30 * DAY), 0)

    def test_unanswered_question_repeats_every_24_hours(self):
        asked = self.approved_at + 7 * DAY
        self.assertEqual(self.run_at(asked), 1)
        self.assertEqual(self.run_at(asked + timedelta(hours=23)), 0)
        self.assertEqual(self.run_at(asked + DAY), 1)
        self.assertEqual(self.run_at(asked + 2 * DAY), 1)
        self.assertEqual(self.reminders(), 3)
        # still awaiting an answer after the repeats
        self.assertTrue(
            Reservation.objects.awaiting_answer()
            .filter(pk=self.reservation.pk).exists()
        )
        answered = asked + 2 * DAY + timedelta(hours=1)
        with mock.patch("django.utils.timezone.now", return_value=answered):
            self.assertEqual(self.answer(True).status_code, 200)
        self.assertFalse(
            Reservation.objects.awaiting_answer()
            .filter(pk=self.reservation.pk).exists()
        )

    def test_other_seller_can_not_answer(self):
        self.run_at(self.approved_at + 7 * DAY)
        other = make_user(Role.SELLER, self.company, self.almaty)
        response = client_for(other).post(
            f"{URL}{self.reservation.pk}/answer/", {"still_needed": False},
            format="json",
        )
        self.assertEqual(response.status_code, 404)

    def test_goods_in_transit_are_not_asked_and_delivery_restarts_week(self):
        seller = make_user(Role.SELLER, self.company, self.astana)
        transfer = services.create_reservation(
            seller, self.product, self.almaty, Decimal(10)
        )
        services.approve(transfer.pk, self.manager)
        services.ship(transfer.pk, self.manager)
        start = timezone.now()
        services.process_due_reminders(now=start + 10 * DAY)
        self.assertFalse(Notification.objects.filter(
            user=seller, type=NotificationType.RESERVATION_REMINDER
        ).exists())
        services.receive(transfer.pk, self.astana_manager)
        delivered = Reservation.objects.get(pk=transfer.pk).delivered_at
        services.process_due_reminders(now=delivered + 6 * DAY)
        self.assertFalse(Notification.objects.filter(
            user=seller, type=NotificationType.RESERVATION_REMINDER
        ).exists())
        services.process_due_reminders(now=delivered + 7 * DAY)
        self.assertTrue(Notification.objects.filter(
            user=seller, type=NotificationType.RESERVATION_REMINDER
        ).exists())
        # "no" in the destination city frees the goods there
        response = client_for(seller).post(
            f"{URL}{transfer.pk}/answer/", {"still_needed": False},
            format="json",
        )
        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(stock_of(self.product, self.astana),
                         (Decimal(10), Decimal(0)))

    def test_opening_notifications_sends_due_reminders(self):
        Reservation.objects.filter(pk=self.reservation.pk).update(
            next_reminder_at=timezone.now() - DAY
        )
        response = client_for(self.seller).get(
            "/api/v1/notifications/unread-count/"
        )
        self.assertEqual(response.data["count"], 2)  # approved + reminder
        self.assertEqual(self.reminders(), 1)

    def test_management_command(self):
        Reservation.objects.filter(pk=self.reservation.pk).update(
            next_reminder_at=timezone.now() - DAY
        )
        call_command("send_reservation_reminders", stdout=mock.MagicMock())
        self.assertEqual(self.reminders(), 1)

    @override_settings(JOB_TOKEN="job-secret-for-tests")
    def test_job_endpoint_needs_the_token(self):
        Reservation.objects.filter(pk=self.reservation.pk).update(
            next_reminder_at=timezone.now() - DAY
        )
        url = "/api/v1/jobs/reminders/"
        self.assertEqual(APIClient().post(url).status_code, 404)
        self.assertEqual(
            APIClient().post(url, HTTP_X_JOB_TOKEN="wrong").status_code, 404
        )
        response = APIClient().post(url, HTTP_X_JOB_TOKEN="job-secret-for-tests")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data, {"sent": 1})

    def test_job_endpoint_off_without_token(self):
        response = APIClient().post("/api/v1/jobs/reminders/",
                                    HTTP_X_JOB_TOKEN="")
        self.assertEqual(response.status_code, 404)
