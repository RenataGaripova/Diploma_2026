# DRF modules
from rest_framework.throttling import AnonRateThrottle


class LoginThrottle(AnonRateThrottle):
    """Limits password guessing: login attempts per IP address."""

    scope = "login"


class InvitationThrottle(AnonRateThrottle):
    """Limits guessing of invitation links: check/accept per IP address."""

    scope = "invitation"
