"""The database itself refuses links between companies (PostgreSQL)."""

# Python modules
import unittest
from decimal import Decimal

# Django modules
from django.db import IntegrityError, connection, transaction
from django.test import TestCase, tag

# Project modules
from apps.abstracts.choices import HistoryEvent
from apps.abstracts.testing import Role, make_company, make_product, make_user
from apps.history.models import History
from apps.inventory.models import Stock
from apps.notifications.models import Notification
from apps.reservations.models import Reservation
from apps.users.models import Invitation


@tag("isolation")
@unittest.skipUnless(
    connection.vendor == "postgresql", "constraints live in PostgreSQL"
)
class DatabaseRefusesCrossCompanyLinks(TestCase):
    """A raw save() without clean() still can not mix companies."""

    def setUp(self) -> None:
        self.a, wa = make_company(name="A")
        self.b, wb = make_company(name="B")
        self.wa, self.wb = wa["Алматы"], wb["Алматы"]
        self.pa = make_product(self.a)
        self.pb = make_product(self.b)
        self.ua = make_user(Role.SELLER, self.a, self.wa)
        self.ub = make_user(Role.SELLER, self.b, self.wb)
        self.owner = make_user(Role.PLATFORM_ADMIN)

    def assertRefused(self, save):
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                save()

    def test_stock_with_other_company_product(self):
        self.assertRefused(lambda: Stock.objects.create(
            company=self.a, product=self.pb, warehouse=self.wa
        ))
        self.assertRefused(lambda: Stock.objects.create(
            company=self.a, product=self.pa, warehouse=self.wb
        ))

    def test_reservation_links(self):
        base = dict(company=self.a, product=self.pa, source_warehouse=self.wa,
                    destination_warehouse=self.wa, quantity=Decimal(1),
                    requested_by=self.ua)
        Reservation.objects.create(**base)  # the right one is fine
        for field, value in (("product", self.pb),
                             ("source_warehouse", self.wb),
                             ("requested_by", self.ub),
                             ("reviewed_by", self.ub)):
            data = {**base, field: value}
            if field == "source_warehouse":
                data["delivery_status"] = "pending"
            self.assertRefused(lambda: Reservation.objects.create(**data))

    def test_user_with_other_company_warehouse(self):
        self.assertRefused(lambda: make_user(Role.SELLER, self.a, self.wb))

    def test_notification_to_other_company_user(self):
        reservation = Reservation.objects.create(
            company=self.a, product=self.pa, source_warehouse=self.wa,
            destination_warehouse=self.wa, quantity=Decimal(1),
            requested_by=self.ua,
        )
        self.assertRefused(lambda: Notification.objects.create(
            company=self.a, user=self.ub, type="reservation_new",
            reservation=reservation,
        ))

    def test_history_user_may_be_owner_but_not_other_company(self):
        History.objects.create(company=self.a, user=self.owner,
                               event=HistoryEvent.WAREHOUSE_CREATED,
                               warehouse=self.wa)
        self.assertRefused(lambda: History.objects.create(
            company=self.a, user=self.ub,
            event=HistoryEvent.WAREHOUSE_CREATED, warehouse=self.wa,
        ))

    def test_invitation_created_by_owner_allowed_other_admin_refused(self):
        admin_b = make_user(Role.ADMIN, self.b)
        ok = Invitation(company=self.a, phone="+77050000001", role="admin",
                        created_by=self.owner)
        ok.issue_token()
        ok.save()
        bad = Invitation(company=self.a, phone="+77050000002", role="admin",
                         created_by=admin_b)
        bad.issue_token()
        self.assertRefused(bad.save)
