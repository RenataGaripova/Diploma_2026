# DRF modules
from rest_framework.throttling import AnonRateThrottle, SimpleRateThrottle

# Project modules
from apps.users.models import CustomUserManager


class LoginThrottle(AnonRateThrottle):
    """Limits login attempts per client address."""

    scope = "login"


class LoginPhoneThrottle(SimpleRateThrottle):
    """
    Limits login attempts per phone number, whatever address they come
    from: password guessing for one account stays slow even if the
    attacker changes addresses.
    """

    scope = "login_phone"

    def get_cache_key(self, request, view) -> str | None:
        phone = CustomUserManager.normalize_phone(
            str(request.data.get("phone", ""))[:32]
        )
        if not phone:
            return None
        return self.cache_format % {"scope": self.scope, "ident": phone}


class InvitationThrottle(AnonRateThrottle):
    """Limits guessing of invitation links: check/accept per IP address."""

    scope = "invitation"
