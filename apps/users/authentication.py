# Python modules
from typing import Optional

# Django modules
from django.utils.translation import gettext_lazy as _

# Third party modules
from rest_framework_simplejwt.authentication import JWTAuthentication
from rest_framework_simplejwt.exceptions import AuthenticationFailed
from rest_framework_simplejwt.tokens import Token

# Project modules
from apps.users.models import CustomUser


def is_user_allowed(user: Optional[CustomUser]) -> bool:
    """Returns True if the user and his company (if any) are active."""
    if user is None or not user.is_active:
        return False
    # Platform admin has no company
    return user.company_id is None or user.company.is_active


class ActiveUserJWTAuthentication(JWTAuthentication):
    """Custom JWT authentication class. Blocks users of deactivated companies."""

    def get_user(self, validated_token: Token) -> CustomUser:
        """Returns the token's user if he may still work in the system."""
        user: CustomUser = super().get_user(validated_token)
        if not is_user_allowed(user):
            raise AuthenticationFailed(
                _("Your account or company has been deactivated."),
                code="user_inactive",
            )
        return user
