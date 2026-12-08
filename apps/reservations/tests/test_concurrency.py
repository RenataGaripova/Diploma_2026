"""
Two employees act at the same moment (PostgreSQL only).

Every test starts two threads with their own database connections. A short
sleep inside Stock.change() keeps the first transaction open while the second
one arrives, so the race always happens instead of by luck. The control test
removes the row lock and shows that the checks then catch the damage.
"""

# Python modules
import threading
import time
import unittest
from datetime import timedelta
from decimal import Decimal
from typing import Any, Callable
from unittest import mock

# Django modules
from django.db import connection, connections
from django.test import TransactionTestCase, tag
from django.utils import timezone

# Project modules
from apps.abstracts.choices import ReservationStatus
from apps.abstracts.helpers import BusinessRuleError
from apps.abstracts.testing import (
    Role,
    check_reserve_invariant,
    make_company,
    make_product,
    make_user,
    receive,
    stock_of,
)
from apps.inventory.models import Stock, StockManager
from apps.notifications.models import Notification
from apps.reservations import services
from apps.reservations.models import Reservation

ORIGINAL_CHANGE = Stock.change


def slow_change(self: Stock, *args: Any, **kwargs: Any) -> None:
    """Stock.change that waits, so a parallel transaction arrives meanwhile."""
    time.sleep(0.3)
    ORIGINAL_CHANGE(self, *args, **kwargs)


def run_together(*operations: Callable[[], Any]) -> list[Any]:
    """Runs the operations in parallel threads, returns results or errors."""
    barrier = threading.Barrier(len(operations))
    results: list[Any] = [None] * len(operations)

    def worker(index: int, operation: Callable[[], Any]) -> None:
        try:
            barrier.wait(timeout=10)
            results[index] = operation()
        except Exception as error:  # collected and checked by the test
            results[index] = error
        finally:
            connections.close_all()

    threads = [
        threading.Thread(target=worker, args=(i, op))
        for i, op in enumerate(operations)
    ]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=30)
    return results


@tag("concurrency")
@unittest.skipUnless(
    connection.vendor == "postgresql", "row locks need PostgreSQL"
)
class ConcurrentReservationTests(TransactionTestCase):
    """Parallel operations never reserve or release the same goods twice."""

    def setUp(self) -> None:
        self.company, wh = make_company(cities=("Алматы", "Астана"))
        self.almaty, self.astana = wh["Алматы"], wh["Астана"]
        self.manager = make_user(
            Role.WAREHOUSE_MANAGER, self.company, self.almaty
        )
        self.manager2 = make_user(
            Role.WAREHOUSE_MANAGER, self.company, self.almaty
        )
        self.seller = make_user(Role.SELLER, self.company, self.astana)
        self.seller2 = make_user(Role.SELLER, self.company, self.almaty)
        self.product = make_product(self.company)
        receive(self.product, self.almaty, 100, self.manager)

    def reserve(self, seller, quantity) -> Reservation:
        return services.create_reservation(
            seller, self.product, self.almaty, Decimal(quantity)
        )

    @mock.patch.object(Stock, "change", slow_change)
    def test_two_approvals_can_not_reserve_the_same_goods(self):
        first = self.reserve(self.seller, 60)
        second = self.reserve(self.seller2, 60)
        results = run_together(
            lambda: services.approve(first.pk, self.manager),
            lambda: services.approve(second.pk, self.manager2),
        )
        approved = [r for r in results if isinstance(r, Reservation)]
        refused = [r for r in results if isinstance(r, BusinessRuleError)]
        self.assertEqual(len(approved), 1, results)
        self.assertEqual(len(refused), 1, results)
        self.assertEqual(refused[0].status, 400)
        self.assertEqual(stock_of(self.product, self.almaty),
                         (Decimal(100), Decimal(60)))
        check_reserve_invariant(self, self.company)

    @mock.patch.object(Stock, "change", slow_change)
    def test_same_request_approved_twice_reserves_once(self):
        reservation = self.reserve(self.seller, 30)
        results = run_together(
            lambda: services.approve(reservation.pk, self.manager),
            lambda: services.approve(reservation.pk, self.manager2),
        )
        errors = [r for r in results if isinstance(r, BusinessRuleError)]
        self.assertEqual(len(errors), 1, results)
        self.assertEqual(errors[0].status, 409)
        self.assertEqual(stock_of(self.product, self.almaty)[1], Decimal(30))
        check_reserve_invariant(self, self.company)

    @mock.patch.object(Stock, "change", slow_change)
    def test_release_and_sellers_no_release_once(self):
        reservation = self.reserve(self.seller2, 40)
        services.approve(reservation.pk, self.manager)
        Reservation.objects.filter(pk=reservation.pk).update(
            last_reminder_at=timezone.now()
        )
        results = run_together(
            lambda: services.release(reservation.pk, self.manager),
            lambda: services.answer_reminder(
                reservation.pk, self.seller2, still_needed=False
            ),
        )
        self.assertEqual(
            sum(isinstance(r, Reservation) for r in results), 1, results
        )
        self.assertEqual(stock_of(self.product, self.almaty),
                         (Decimal(100), Decimal(0)))
        check_reserve_invariant(self, self.company)

    def test_parallel_reminder_jobs_send_one_reminder(self):
        reservation = self.reserve(self.seller2, 10)
        services.approve(reservation.pk, self.manager)
        later = timezone.now() + timedelta(days=8)
        results = run_together(
            lambda: services.process_due_reminders(now=later),
            lambda: services.process_due_reminders(now=later),
        )
        self.assertEqual(sum(results), 1, results)
        self.assertEqual(
            Notification.objects.filter(
                reservation=reservation, type="reservation_reminder"
            ).count(),
            1,
        )

    @mock.patch.object(Stock, "change", slow_change)
    def test_control_without_the_lock_the_goods_are_reserved_twice(self):
        """Proves the tests above can fail: no row lock -> lost update."""

        def unlocked(manager, company_id, product_id, warehouse_id):
            stock, _ = Stock.objects.get_or_create(
                product_id=product_id, warehouse_id=warehouse_id,
                defaults={"company_id": company_id},
            )
            return stock

        first = self.reserve(self.seller, 60)
        second = self.reserve(self.seller2, 60)
        with mock.patch.object(StockManager, "get_locked", unlocked):
            run_together(
                lambda: services.approve(first.pk, self.manager),
                lambda: services.approve(second.pk, self.manager2),
            )
        approved = Reservation.objects.filter(
            status=ReservationStatus.APPROVED
        ).count()
        self.assertEqual(approved, 2, "without the lock both get approved")
        with self.assertRaises(AssertionError):
            check_reserve_invariant(self, self.company)
