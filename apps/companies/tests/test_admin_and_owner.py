# Django modules
from django.core.cache import cache
from django.test import TestCase
from rest_framework.test import APIClient

# Project modules
from apps.abstracts.testing import (
    TEST_PASSWORD,
    Role,
    client_for,
    make_company,
    make_product,
    make_user,
    receive,
)
from apps.companies.models import Company
from apps.history.models import History
from apps.users.models import CustomUser

GOOD_PASSWORD = "Qazaq-Sklad-2026"


class OwnerTests(TestCase):
    """Process 1 of the spec: the owner connects a company."""

    def setUp(self) -> None:
        cache.clear()
        self.owner = make_user(Role.PLATFORM_ADMIN)

    def test_owner_creates_company_and_first_admin_registers(self):
        response = client_for(self.owner).post(
            "/api/v1/platform/companies/",
            {"name": "ТОО «Жаңа»", "admin_phone": "8 701 222 33 44"},
            format="json",
        )
        self.assertEqual(response.status_code, 201, response.data)
        token = response.data["invite_url"].rsplit("/", 1)[-1]
        response = APIClient().post("/api/v1/invitations/accept/", {
            "token": token, "first_name": "Ерлан", "last_name": "Әбенов",
            "password": GOOD_PASSWORD, "password_confirm": GOOD_PASSWORD,
        }, format="json")
        self.assertEqual(response.status_code, 201, response.data)
        admin = CustomUser.objects.get(phone="+77012223344")
        self.assertEqual(admin.role, Role.ADMIN)
        self.assertEqual(admin.company.name, "ТОО «Жаңа»")
        self.assertEqual(admin.created_by, self.owner)
        listing = client_for(self.owner).get("/api/v1/platform/companies/")
        self.assertEqual(listing.data[0]["admins"][0]["id"], admin.pk)

    def test_deactivation_blocks_company_people(self):
        company, wh = make_company()
        seller = make_user(Role.SELLER, company, wh["Алматы"])
        response = client_for(self.owner).post(
            f"/api/v1/platform/companies/{company.pk}/deactivate/"
        )
        self.assertFalse(response.data["is_active"])
        login = APIClient().post("/api/v1/auth/login/", {
            "phone": seller.phone, "password": TEST_PASSWORD
        }, format="json")
        self.assertEqual(login.status_code, 400)
        client_for(self.owner).post(
            f"/api/v1/platform/companies/{company.pk}/activate/"
        )
        login = APIClient().post("/api/v1/auth/login/", {
            "phone": seller.phone, "password": TEST_PASSWORD
        }, format="json")
        self.assertEqual(login.status_code, 200)
        self.assertEqual(
            History.objects.filter(company=company,
                                   event__startswith="company_").count(), 2
        )

    def test_owner_sets_admin_password(self):
        company, _ = make_company()
        admin = make_user(Role.ADMIN, company)
        url = (f"/api/v1/platform/companies/{company.pk}/admins/"
               f"{admin.pk}/set-password/")
        self.assertEqual(client_for(self.owner).post(
            url, {"password": "123"}, format="json").status_code, 400)
        self.assertEqual(client_for(self.owner).post(
            url, {"password": GOOD_PASSWORD}, format="json").status_code, 204)
        admin.refresh_from_db()
        self.assertTrue(admin.check_password(GOOD_PASSWORD))

    def test_bad_company_data(self):
        for body in ({"name": "", "admin_phone": "+77010001122"},
                     {"name": "X", "admin_phone": "abc"}):
            response = client_for(self.owner).post(
                "/api/v1/platform/companies/", body, format="json")
            self.assertEqual(response.status_code, 400, body)
        self.assertEqual(Company.objects.count(), 0)


class AdminTests(TestCase):
    """Process 1: the admin adds warehouses and manages employees."""

    def setUp(self) -> None:
        cache.clear()
        self.company, wh = make_company(cities=("Алматы",))
        self.almaty = wh["Алматы"]
        self.admin = make_user(Role.ADMIN, self.company)
        self.seller = make_user(Role.SELLER, self.company, self.almaty)
        self.client_ = client_for(self.admin)

    def test_warehouses_and_single_warehouse_flag(self):
        me = client_for(self.seller).get("/api/v1/auth/me/").data
        self.assertFalse(me["has_multiple_warehouses"])
        response = self.client_.post("/api/v1/warehouses/", {
            "name": "Склад Шымкент", "city": "Шымкент", "address": "ул. Абая 1"
        }, format="json")
        self.assertEqual(response.status_code, 201, response.data)
        me = client_for(self.seller).get("/api/v1/auth/me/").data
        self.assertTrue(me["has_multiple_warehouses"])
        dup = self.client_.post("/api/v1/warehouses/", {
            "name": "Склад Шымкент", "city": "Шымкент"}, format="json")
        self.assertEqual(dup.status_code, 400)

    def test_warehouse_with_people_or_goods_stays_active(self):
        url = f"/api/v1/warehouses/{self.almaty.pk}/"
        response = self.client_.patch(url, {"is_active": False}, format="json")
        self.assertEqual(response.status_code, 400)
        self.seller.is_active = False
        self.seller.save()
        manager = make_user(Role.WAREHOUSE_MANAGER, self.company, self.almaty)
        receive(make_product(self.company), self.almaty, 1, manager)
        manager.is_active = False
        manager.save()
        response = self.client_.patch(url, {"is_active": False}, format="json")
        self.assertEqual(response.status_code, 400)
        self.assertIn("goods", response.data["detail"])

    def test_change_role_and_warehouse(self):
        other = self.client_.post("/api/v1/warehouses/", {
            "name": "Склад 2", "city": "Тараз"}, format="json").data
        url = f"/api/v1/employees/{self.seller.pk}/"
        response = self.client_.patch(url, {
            "role": "warehouse_manager", "warehouse": other["id"],
            "job_title": "Кладовщик",
        }, format="json")
        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(response.data["role"], "warehouse_manager")
        self.assertEqual(response.data["warehouse"]["city"], "Тараз")
        events = set(History.objects.filter(employee=self.seller)
                     .values_list("event", flat=True))
        self.assertTrue({"user_role_changed", "user_warehouse_changed",
                         "user_updated"} <= events)
        response = self.client_.patch(url, {"warehouse": None}, format="json")
        self.assertEqual(response.status_code, 400)
        response = self.client_.patch(url, {"role": "platform_admin"},
                                      format="json")
        self.assertEqual(response.status_code, 400)

    def test_admin_can_not_lock_himself_out(self):
        url = f"/api/v1/employees/{self.admin.pk}/"
        self.assertEqual(self.client_.patch(url, {"role": "seller"},
                                            format="json").status_code, 400)
        self.assertEqual(self.client_.post(f"{url}deactivate/").status_code,
                         400)

    def test_deactivate_and_temporary_password(self):
        url = f"/api/v1/employees/{self.seller.pk}/"
        self.assertFalse(self.client_.post(f"{url}deactivate/")
                         .data["is_active"])
        login = APIClient().post("/api/v1/auth/login/", {
            "phone": self.seller.phone, "password": TEST_PASSWORD
        }, format="json")
        self.assertEqual(login.status_code, 400)
        self.client_.post(f"{url}activate/")
        self.assertEqual(self.client_.post(
            f"{url}set-password/", {"password": GOOD_PASSWORD},
            format="json").status_code, 204)
        login = APIClient().post("/api/v1/auth/login/", {
            "phone": self.seller.phone, "password": GOOD_PASSWORD
        }, format="json")
        self.assertEqual(login.status_code, 200)

    def test_history_lists_actions(self):
        self.client_.post(f"/api/v1/employees/{self.seller.pk}/deactivate/")
        data = self.client_.get("/api/v1/history/").data
        self.assertEqual(data["results"][0]["event"], "user_deactivated")
        self.assertEqual(data["results"][0]["target"]["kind"], "employee")
