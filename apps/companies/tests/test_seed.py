# Django modules
from io import StringIO

from django.core.management import call_command
from django.test import TestCase

# Project modules
from apps.abstracts.testing import check_reserve_invariant
from apps.companies.models import Company
from apps.users.models import CustomUser


class SeedDemoTests(TestCase):
    """The demo command creates consistent data once."""

    def test_seed_is_consistent_and_idempotent(self):
        out = StringIO()
        call_command("seed_demo", password="Demo-Pass-2026", stdout=out)
        self.assertIn("+70000000021", out.getvalue())
        self.assertNotIn("Demo-Pass-2026", out.getvalue())
        demo = Company.objects.get(name="ТОО «Демо Снаб»")
        self.assertEqual(demo.warehouses.count(), 3)
        self.assertEqual(
            set(CustomUser.objects.values_list("role", flat=True)),
            {"platform_admin", "admin", "warehouse_manager", "seller"},
        )
        for company in Company.objects.all():
            check_reserve_invariant(self, company)
        out = StringIO()
        call_command("seed_demo", if_empty=True, stdout=out)
        self.assertIn("nothing to do", out.getvalue())

    def test_ensure_owner(self):
        out = StringIO()
        call_command("ensure_owner", stdout=out)
        self.assertIn("No owner", out.getvalue())
        with self.settings():
            import os
            os.environ["SMARTSTOCK_OWNER_PHONE"] = "+70000009999"
            os.environ["SMARTSTOCK_OWNER_PASSWORD"] = "Owner-Pass-2026"
            try:
                call_command("ensure_owner", stdout=out)
            finally:
                del os.environ["SMARTSTOCK_OWNER_PHONE"]
                del os.environ["SMARTSTOCK_OWNER_PASSWORD"]
        self.assertTrue(CustomUser.objects.filter(
            phone="+70000009999", role="platform_admin").exists())
