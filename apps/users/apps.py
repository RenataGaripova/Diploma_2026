from django.apps import AppConfig
from django.utils.translation import gettext_lazy as _


class UsersConfig(AppConfig):
    name = "apps.users"
    verbose_name = _("Users")

    def ready(self) -> None:
        """Registers the OpenAPI extension for the custom JWT authentication."""
        import apps.users.schema  # noqa: F401
