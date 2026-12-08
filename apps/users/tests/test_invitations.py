# Python modules
from datetime import timedelta

# Django modules
from django.core.cache import cache
from django.test import TestCase
from django.utils import timezone
from rest_framework.test import APIClient

# Project modules
from apps.abstracts.choices import HistoryEvent
from apps.abstracts.testing import Role, client_for, make_company, make_user
from apps.history.models import History
from apps.users.models import CustomUser, Invitation

URL = "/api/v1/invitations/"
GOOD_PASSWORD = "Qazaq-Sklad-2026"


def token_of(response) -> str:
    return response.data["invite_url"].rsplit("/", 1)[-1]


class InvitationTests(TestCase):
    """Invite → check → accept, one-time links, data only from the invite."""

    def setUp(self) -> None:
        cache.clear()
        self.company, wh = make_company(name="ТОО «Гамма»")
        self.almaty = wh["Алматы"]
        self.admin = make_user(Role.ADMIN, self.company)
        self.other_company, other_wh = make_company(name="ТОО «Чужая»")
        self.other_warehouse = other_wh["Алматы"]

    def invite(self, **data):
        payload = {"phone": "+7 701 555 44 33", "role": "seller",
                   "warehouse": self.almaty.pk}
        payload.update(data)
        return client_for(self.admin).post(URL, payload, format="json")

    def accept(self, token, **data):
        payload = {"token": token, "first_name": "Айгерім",
                   "last_name": "Сәрсенова", "password": GOOD_PASSWORD,
                   "password_confirm": GOOD_PASSWORD}
        payload.update(data)
        return APIClient().post(f"{URL}accept/", payload, format="json")

    def test_full_flow_creates_logged_in_seller(self):
        response = self.invite()
        self.assertEqual(response.status_code, 201, response.data)
        token = token_of(response)
        stored = Invitation.objects.get(pk=response.data["id"])
        self.assertNotEqual(stored.token_hash, token)
        self.assertEqual(stored.token_hash, Invitation.hash_token(token))
        self.assertEqual(stored.phone, "+77015554433")

        preview = APIClient().post(f"{URL}check/", {"token": token},
                                   format="json")
        self.assertEqual(preview.status_code, 200)
        self.assertEqual(preview.data["company"], "ТОО «Гамма»")
        self.assertEqual(preview.data["role"], "seller")

        # a forged role in the form is ignored
        response = self.accept(token, role="admin", company=99)
        self.assertEqual(response.status_code, 201, response.data)
        self.assertIn("access", response.data)
        self.assertIn("refresh_token", response.cookies)
        user = CustomUser.objects.get(phone="+77015554433")
        self.assertEqual(user.role, Role.SELLER)
        self.assertEqual(user.company, self.company)
        self.assertEqual(user.warehouse, self.almaty)
        self.assertEqual(user.first_name, "Айгерім")
        self.assertTrue(History.objects.filter(
            event=HistoryEvent.USER_CREATED, employee=user
        ).exists())

        # the link is one-time
        self.assertEqual(self.accept(token).status_code, 404)

    def test_invalid_links_all_give_the_same_404(self):
        expired = token_of(self.invite(phone="+77010000001"))
        Invitation.objects.filter(phone="+77010000001").update(
            expires_at=timezone.now() - timedelta(minutes=1)
        )
        cancelled_response = self.invite(phone="+77010000002")
        cancelled = token_of(cancelled_response)
        client_for(self.admin).post(
            f"{URL}{cancelled_response.data['id']}/cancel/"
        )
        resent_response = self.invite(phone="+77010000003")
        old = token_of(resent_response)
        client_for(self.admin).post(
            f"{URL}{resent_response.data['id']}/resend/"
        )
        inactive = token_of(self.invite(phone="+77010000004"))
        Invitation.objects.filter(phone="+77010000004").update(
            company=self.company
        )

        answers = []
        for token in (expired, cancelled, old, "garbage", ""):
            response = APIClient().post(f"{URL}check/", {"token": token},
                                        format="json")
            answers.append((response.status_code, response.data))
        self.assertTrue(all(code in (400, 404) for code, _ in answers))
        details = {str(d.get("detail")) for code, d in answers if code == 404}
        self.assertEqual(details, {
            "The invitation link is invalid or has expired."
        })

        self.company.is_active = False
        self.company.save()
        response = APIClient().post(f"{URL}check/", {"token": inactive},
                                    format="json")
        self.assertEqual(response.status_code, 404)

    def test_validation_rules(self):
        make_user(Role.SELLER, self.company, self.almaty, phone="+77017770000")
        cases = {
            "platform admin": {"role": "platform_admin"},
            "seller without warehouse": {"warehouse": None},
            "warehouse of another company": {
                "warehouse": self.other_warehouse.pk
            },
            "registered phone": {"phone": "+77017770000"},
            "bad phone": {"phone": "12"},
        }
        for name, data in cases.items():
            self.assertEqual(self.invite(**data).status_code, 400, name)
        self.assertEqual(self.invite().status_code, 201)
        # a second pending invitation for the same phone
        self.assertEqual(self.invite().status_code, 400)

    def test_admin_can_be_invited_without_warehouse(self):
        response = self.invite(role="admin", warehouse=None)
        self.assertEqual(response.status_code, 201, response.data)

    def test_password_rules(self):
        token = token_of(self.invite())
        self.assertEqual(
            self.accept(token, password="123", password_confirm="123")
            .status_code, 400)
        self.assertEqual(
            self.accept(token, password_confirm="Other-2026-pass")
            .status_code, 400)
        self.assertEqual(self.accept(token).status_code, 201)

    def test_only_company_admin_manages_invitations(self):
        manager = make_user(Role.WAREHOUSE_MANAGER, self.company, self.almaty)
        seller = make_user(Role.SELLER, self.company, self.almaty)
        for user in (manager, seller):
            self.assertEqual(client_for(user).get(URL).status_code, 403)
            self.assertEqual(
                client_for(user).post(URL, {}, format="json").status_code, 403
            )

    def test_admin_does_not_see_other_company_invitations(self):
        other_admin = make_user(Role.ADMIN, self.other_company)
        own = self.invite().data["id"]
        self.assertEqual(client_for(other_admin).get(URL).data, [])
        for path in ("", "resend/", "cancel/"):
            method = "get" if not path else "post"
            response = getattr(client_for(other_admin), method)(
                f"{URL}{own}/{path}"
            )
            self.assertEqual(response.status_code, 404, path)
