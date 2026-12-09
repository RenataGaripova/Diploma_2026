# Django modules
from django.core.cache import cache
from django.test import TestCase

# Project modules
from apps.abstracts.testing import (
    TEST_PASSWORD,
    Role,
    client_for,
    make_company,
    make_user,
)
from rest_framework.test import APIClient

LOGIN = "/api/v1/auth/login/"
REFRESH = "/api/v1/auth/refresh/"
LOGOUT = "/api/v1/auth/logout/"
ME = "/api/v1/auth/me/"


class AuthTests(TestCase):
    """Login by phone, refresh cookie, logout, me."""

    def setUp(self) -> None:
        cache.clear()  # login attempts are counted in the cache
        self.company, wh = make_company(name="ТОО «Бета»")
        self.warehouse = wh["Алматы"]
        self.user = make_user(
            Role.SELLER, self.company, self.warehouse, phone="+77011234567"
        )

    def login(self, client: APIClient, phone: str, password=TEST_PASSWORD):
        return client.post(LOGIN, {"phone": phone, "password": password},
                           format="json")

    def test_login_with_any_phone_format(self):
        for phone in ("+77011234567", "87011234567", "8 (701) 123-45-67"):
            response = self.login(APIClient(), phone)
            self.assertEqual(response.status_code, 200, phone)
            self.assertIn("access", response.data)
            self.assertNotIn("refresh", response.data)
            cookie = response.cookies["refresh_token"]
            self.assertTrue(cookie["httponly"])
            self.assertEqual(cookie["samesite"], "Strict")
            self.assertEqual(cookie["path"], "/api/v1/auth/")

    def test_wrong_password_same_error_as_unknown_phone(self):
        wrong = self.login(APIClient(), "+77011234567", "nope")
        unknown = self.login(APIClient(), "+77999999999")
        self.assertEqual(wrong.status_code, 400)
        self.assertEqual(wrong.data, unknown.data)

    def test_refresh_rotates_cookie_and_old_one_stops_working(self):
        client = APIClient()
        self.login(client, "+77011234567")
        old = client.cookies["refresh_token"].value
        response = client.post(REFRESH)
        self.assertEqual(response.status_code, 200)
        self.assertNotEqual(client.cookies["refresh_token"].value, old)
        replay = APIClient()
        replay.cookies["refresh_token"] = old
        self.assertEqual(replay.post(REFRESH).status_code, 401)

    def test_refresh_without_cookie(self):
        self.assertEqual(APIClient().post(REFRESH).status_code, 401)

    def test_logout_blacklists_refresh(self):
        client = APIClient()
        self.login(client, "+77011234567")
        token = client.cookies["refresh_token"].value
        self.assertEqual(client.post(LOGOUT).status_code, 204)
        replay = APIClient()
        replay.cookies["refresh_token"] = token
        self.assertEqual(replay.post(REFRESH).status_code, 401)

    def test_me_has_company_name_and_warehouse(self):
        data = client_for(self.user).get(ME).data
        self.assertEqual(data["company_name"], "ТОО «Бета»")
        self.assertEqual(data["warehouse_detail"]["city"], "Алматы")
        self.assertTrue(data["has_multiple_warehouses"])

    def test_deactivated_company_can_not_log_in_or_use_token(self):
        client = APIClient()
        access = self.login(client, "+77011234567").data["access"]
        self.company.is_active = False
        self.company.save()
        self.assertEqual(self.login(APIClient(), "+77011234567").status_code,
                         400)
        api = APIClient()
        api.credentials(HTTP_AUTHORIZATION=f"Bearer {access}")
        self.assertEqual(api.get(ME).status_code, 401)
        self.assertEqual(client.post(REFRESH).status_code, 401)

    def test_deactivated_user_can_not_log_in(self):
        self.user.is_active = False
        self.user.save()
        self.assertEqual(self.login(APIClient(), "+77011234567").status_code,
                         400)

    def test_anonymous_is_refused(self):
        self.assertEqual(APIClient().get(ME).status_code, 401)

    def test_login_attempts_are_limited_per_phone(self):
        client = APIClient()
        codes = [
            self.login(client, "+77011234567", "wrong").status_code
            for _ in range(7)
        ]
        self.assertEqual(codes[:5], [400] * 5)
        self.assertEqual(codes[5:], [429, 429])

    def test_forged_forwarded_for_does_not_lift_the_limit(self):
        """A fake X-Forwarded-For per request must not reset the counter."""
        codes = [
            APIClient().post(
                LOGIN, {"phone": "+77011234567", "password": "wrong"},
                format="json", HTTP_X_FORWARDED_FOR=f"10.9.9.{i}",
            ).status_code
            for i in range(8)
        ]
        self.assertIn(429, codes)
        codes = [
            APIClient().post(
                LOGIN, {"phone": f"+7701000{i:04d}", "password": "wrong"},
                format="json", HTTP_X_FORWARDED_FOR=f"10.8.8.{i}",
            ).status_code
            for i in range(32)
        ]
        self.assertIn(429, codes)  # per-address limit uses the socket address
