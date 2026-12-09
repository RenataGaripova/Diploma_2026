"""
Who may call what, on every endpoint of the API.

ACCESS lists every route and method with the roles the spec gives it. The
tests walk all URL patterns, so a new endpoint that is not in the table
fails the suite instead of being silently untested.

- roles:     every role NOT in the table is refused (401/403).
- isolation: employees of company B get 404 for every object of company A,
             and nothing of company A ever appears in their responses.
"""

# Python modules
import json
import re
from decimal import Decimal
from io import BytesIO
from typing import Any, Callable, Optional

# Django modules
from django.core.cache import cache
from django.test import TestCase, tag
from django.urls import URLPattern, URLResolver, get_resolver
from openpyxl import load_workbook
from rest_framework.test import APIClient

# Project modules
from apps.abstracts.testing import (
    Role,
    client_for,
    make_company,
    make_product,
    make_user,
    receive,
)
from apps.notifications.models import Notification
from apps.purchases import services as purchase_services
from apps.reservations import services as reservation_services
from apps.users.models import Invitation

PA, AD, MG, SE = (
    Role.PLATFORM_ADMIN, Role.ADMIN, Role.WAREHOUSE_MANAGER, Role.SELLER
)
EMPLOYEES = (AD, MG, SE)
EVERYONE = (PA, AD, MG, SE)
PUBLIC = "public"  # no login needed (login, refresh, invitation links...)

# (method, route) -> roles allowed by the spec (or PUBLIC)
ACCESS: dict[tuple[str, str], Any] = {
    ("post", "auth/login/"): PUBLIC,
    ("post", "auth/refresh/"): PUBLIC,
    ("post", "auth/logout/"): PUBLIC,
    ("get", "auth/me/"): EVERYONE,
    ("get", "invitations/"): (AD,),
    ("post", "invitations/"): (AD,),
    ("get", "invitations/{pk}/"): (AD,),
    ("post", "invitations/{pk}/resend/"): (AD,),
    ("post", "invitations/{pk}/cancel/"): (AD,),
    ("post", "invitations/check/"): PUBLIC,
    ("post", "invitations/accept/"): PUBLIC,
    # the owner may look at a company's catalog (Renata's design: support)
    ("get", "products/"): EVERYONE,
    ("get", "products/{pk}/"): EVERYONE,
    ("post", "products/"): (AD, MG),
    ("post", "products/{pk}/stock/"): (MG,),
    ("get", "reservations/"): EMPLOYEES,
    ("get", "reservations/{pk}/"): EMPLOYEES,
    ("post", "reservations/"): (SE,),
    ("post", "reservations/{pk}/approve/"): (MG,),
    ("post", "reservations/{pk}/reject/"): (MG,),
    ("post", "reservations/{pk}/ship/"): (MG,),
    ("post", "reservations/{pk}/receive/"): (MG,),
    ("post", "reservations/{pk}/release/"): (MG,),
    ("post", "reservations/{pk}/write-off/"): (MG,),
    ("post", "reservations/{pk}/answer/"): (SE,),
    ("post", "jobs/reminders/"): PUBLIC,  # secret header, tested elsewhere
    ("get", "notifications/"): EMPLOYEES,
    ("get", "notifications/unread-count/"): EMPLOYEES,
    ("post", "notifications/{pk}/read/"): EMPLOYEES,
    ("post", "notifications/read-all/"): EMPLOYEES,
    ("get", "stock/"): EMPLOYEES,
    ("get", "stock/export/"): (AD,),
    ("post", "stock/adjust/"): (MG,),
    ("post", "stock/write-off/"): (MG,),
    ("post", "stock/min-level/"): (MG,),
    ("get", "movements/"): (AD, MG),
    ("get", "dashboard/"): EMPLOYEES,
    ("get", "purchase-requests/"): EMPLOYEES,
    ("get", "purchase-requests/{pk}/"): EMPLOYEES,
    ("post", "purchase-requests/"): (SE,),
    ("post", "purchase-requests/{pk}/status/"): (AD, MG),
    ("get", "warehouses/"): EMPLOYEES,
    ("get", "warehouses/{pk}/"): EMPLOYEES,
    ("post", "warehouses/"): (AD,),
    ("patch", "warehouses/{pk}/"): (AD,),
    ("get", "platform/companies/"): (PA,),
    ("post", "platform/companies/"): (PA,),
    ("get", "platform/companies/{pk}/"): (PA,),
    ("post", "platform/companies/{pk}/invite-admin/"): (PA,),
    ("post", "platform/companies/{pk}/activate/"): (PA,),
    ("post", "platform/companies/{pk}/deactivate/"): (PA,),
    ("post", "platform/companies/{pk}/admins/{admin_id}/set-password/"): (PA,),
    ("get", "employees/"): (AD,),
    ("get", "employees/{pk}/"): (AD,),
    ("patch", "employees/{pk}/"): (AD,),
    ("post", "employees/{pk}/activate/"): (AD,),
    ("post", "employees/{pk}/deactivate/"): (AD,),
    ("post", "employees/{pk}/set-password/"): (AD,),
    ("get", "history/"): (AD,),
    ("get", "assistant/insights/"): EMPLOYEES,
    ("post", "assistant/chat/"): EMPLOYEES,
}
SKIPPED_ROUTES = ("schema/", "docs/swagger/", "docs/redoc/")
MARK = "ZZA"  # appears only in company A's data


def api_routes() -> set[tuple[str, str]]:
    """(method, route) of every endpoint under /api/v1/."""
    routes: set[tuple[str, str]] = set()

    def walk(patterns, prefix: str) -> None:
        for pattern in patterns:
            text = prefix + str(pattern.pattern)
            if isinstance(pattern, URLResolver):
                walk(pattern.url_patterns, text)
                continue
            assert isinstance(pattern, URLPattern)
            if not text.startswith("api/v1/"):
                continue
            route = text.removeprefix("api/v1/").lstrip("^").rstrip("$")
            route = re.sub(r"\(\?P<(\w+)>[^)]*\)", r"{\1}", route)
            if route in SKIPPED_ROUTES:
                continue
            callback = pattern.callback
            actions = getattr(callback, "actions", None)
            if actions:
                methods = set(actions) - {"head"}
            else:
                view = callback.view_class
                methods = {
                    m for m in view.http_method_names
                    if hasattr(view, m) and m not in ("options", "head")
                }
            for method in methods:
                routes.add((method, route))

    walk(get_resolver().url_patterns, "")
    return routes


class World:
    """Two companies with every role and some data in company A."""

    def __init__(self) -> None:
        self.a, wa = make_company(name=f"{MARK} Компания", cities=(
            f"{MARK}-Алматы", f"{MARK}-Астана"
        ))
        self.wa = wa[f"{MARK}-Алматы"]
        self.b, wb = make_company(name="Компания Б", cities=("Алматы",))
        self.wb = wb["Алматы"]
        self.owner = make_user(PA)
        self.users = {
            "a": {
                AD: make_user(AD, self.a, first_name=MARK),
                MG: make_user(MG, self.a, self.wa, first_name=MARK),
                SE: make_user(SE, self.a, self.wa, first_name=MARK),
            },
            "b": {
                AD: make_user(AD, self.b),
                MG: make_user(MG, self.b, self.wb),
                SE: make_user(SE, self.b, self.wb),
            },
        }
        a = self.users["a"]
        self.product = make_product(self.a, sku=f"{MARK}-1",
                                    name=f"{MARK} товар")
        receive(self.product, self.wa, 50, a[MG])
        self.reservation = reservation_services.create_reservation(
            a[SE], self.product, self.wa, Decimal(5), comment=MARK
        )
        self.purchase = purchase_services.create_purchase(
            a[SE], Decimal(3), product_name=f"{MARK} закуп"
        )
        self.invitation = Invitation(
            company=self.a, phone="+77070000099", role=SE, warehouse=self.wa,
            created_by=a[AD],
        )
        self.invitation.issue_token()
        self.invitation.save()

    def pk_for(self, route: str, user: Optional[Any], company: str) -> dict:
        """Ids of company A objects (or of the caller's own notification)."""
        if route.startswith("notifications/"):
            own = (
                Notification.objects.filter(user=user).first()
                if user is not None and user.company_id else None
            )
            return {"pk": own.pk if own else 999999}
        targets: list[tuple[str, Callable[[], int]]] = [
            ("invitations/", lambda: self.invitation.pk),
            ("products/", lambda: self.product.pk),
            ("reservations/", lambda: self.reservation.pk),
            ("purchase-requests/", lambda: self.purchase.pk),
            ("warehouses/", lambda: self.wa.pk),
            ("platform/companies/", lambda: self.a.pk),
            ("employees/", lambda: self.users[company][SE].pk),
        ]
        for prefix, pk in targets:
            if route.startswith(prefix):
                return {"pk": pk(), "admin_id": self.users["a"][AD].pk}
        return {}


def call(client: APIClient, method: str, url: str):
    return getattr(client, method)(url, {}, format="json")


@tag("roles")
class RoleAccessTests(TestCase):
    """Every role is refused what the spec does not give it."""

    def setUp(self) -> None:
        cache.clear()
        self.world = World()

    def test_every_endpoint_is_in_the_access_table(self):
        missing = api_routes() - set(ACCESS)
        self.assertFalse(missing, f"add to ACCESS: {sorted(missing)}")
        stale = set(ACCESS) - api_routes()
        self.assertFalse(stale, f"no such endpoint: {sorted(stale)}")

    def test_roles_not_in_the_table_are_refused(self):
        users = {**self.world.users["a"], PA: self.world.owner}
        checked = 0
        for (method, route), allowed in sorted(ACCESS.items()):
            if allowed == PUBLIC:
                continue
            for role, user in [*users.items(), (None, None)]:
                if role in allowed:
                    continue
                url = "/api/v1/" + route.format(
                    **self.world.pk_for(route, user, "a")
                )
                response = call(client_for(user), method, url)
                expected = (401,) if user is None else (403,)
                self.assertIn(
                    response.status_code, expected,
                    f"{role or 'anonymous'} {method.upper()} {url}: "
                    f"{response.status_code}",
                )
                checked += 1
        self.assertGreater(checked, 150)

    def test_allowed_roles_are_not_refused_by_role(self):
        users = {**self.world.users["a"], PA: self.world.owner}
        for (method, route), allowed in sorted(ACCESS.items()):
            if allowed == PUBLIC:
                continue
            for role in allowed:
                user = users[role]
                url = "/api/v1/" + route.format(
                    **self.world.pk_for(route, user, "a")
                )
                response = call(client_for(user), method, url)
                self.assertNotIn(
                    response.status_code, (401, 403, 405),
                    f"{role} {method.upper()} {url}: {response.status_code}",
                )


@tag("isolation")
class CompanyIsolationTests(TestCase):
    """Company B can neither see nor change anything of company A."""

    def setUp(self) -> None:
        cache.clear()
        self.world = World()

    def test_objects_of_another_company_are_not_found(self):
        checked = 0
        for (method, route), allowed in sorted(ACCESS.items()):
            if allowed == PUBLIC or "{pk}" not in route:
                continue
            if route.startswith("platform/"):
                continue  # the owner manages every company by design
            for role, user in self.world.users["b"].items():
                if role not in allowed:
                    continue
                if route.startswith("notifications/"):
                    pk = Notification.objects.filter(
                        company=self.world.a
                    ).first().pk
                    url = "/api/v1/" + route.format(pk=pk)
                else:
                    url = "/api/v1/" + route.format(
                        **self.world.pk_for(route, user, "a")
                    )
                response = call(client_for(user), method, url)
                self.assertEqual(
                    response.status_code, 404,
                    f"{role} of B {method.upper()} {url}: "
                    f"{response.status_code} {response.data}",
                )
                checked += 1
        self.assertGreater(checked, 25)

    def test_lists_never_show_another_company(self):
        for (method, route), allowed in sorted(ACCESS.items()):
            if method != "get" or allowed == PUBLIC or "{" in route:
                continue
            for role, user in self.world.users["b"].items():
                if role not in allowed:
                    continue
                response = client_for(user).get("/api/v1/" + route)
                self.assertEqual(response.status_code, 200,
                                 f"{role} GET {route}")
                if hasattr(response, "data"):
                    body = json.dumps(response.data, ensure_ascii=False,
                                      default=str)
                else:  # a file (Excel export): every cell value
                    sheet = load_workbook(BytesIO(response.content)).active
                    body = str(list(sheet.iter_rows(values_only=True)))
                    self.assertIn("Товар", body)
                self.assertNotIn(MARK, body, f"{role} of B GET {route}")

    def test_bodies_with_ids_of_another_company_are_refused(self):
        b = self.world.users["b"]
        w = self.world
        cases = [
            (b[SE], "reservations/", {"product": w.product.pk,
                                      "source_warehouse": w.wb.pk,
                                      "quantity": "1"}),
            (b[SE], "reservations/", {"product": make_product(w.b).pk,
                                      "source_warehouse": w.wa.pk,
                                      "quantity": "1"}),
            (b[SE], "purchase-requests/", {"product": w.product.pk,
                                           "quantity": "1"}),
            (b[MG], f"products/{w.product.pk}/stock/",
             {"warehouse": w.wb.pk, "quantity": "1"}),
            (b[MG], "stock/adjust/", {"product": w.product.pk,
                                      "quantity": "1", "comment": "x"}),
            (b[MG], "stock/write-off/", {"product": w.product.pk,
                                         "quantity": "1", "comment": "x"}),
            (b[MG], "stock/min-level/", {"product": w.product.pk,
                                         "min_quantity": "1"}),
            (b[AD], "invitations/", {"phone": "+77071112233", "role": "seller",
                                     "warehouse": w.wa.pk}),
        ]
        for user, route, body in cases:
            response = client_for(user).post("/api/v1/" + route, body,
                                             format="json")
            self.assertIn(response.status_code, (400, 404),
                          f"{route} {body}: {response.status_code}")
        # and nothing changed in company A
        self.assertEqual(w.reservation.__class__.objects.filter(
            company=w.b).count(), 0)

    def test_company_comes_from_the_account_not_the_request(self):
        b = self.world.users["b"]
        response = client_for(b[AD]).get(
            "/api/v1/products/", {"company": self.world.a.pk}
        )
        self.assertNotIn(MARK, json.dumps(response.data, ensure_ascii=False))
