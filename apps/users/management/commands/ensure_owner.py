"""
Creates the service owner (platform admin) from environment variables if
there is none yet. Runs at every start of the hosted app, where no shell
is available for createsuperuser.

    SMARTSTOCK_OWNER_PHONE, SMARTSTOCK_OWNER_PASSWORD
"""

# Python modules
import os

# Django modules
from django.contrib.auth.password_validation import validate_password
from django.core.management.base import BaseCommand

# Project modules
from apps.users.models import CustomUser


class Command(BaseCommand):
    """Idempotent: does nothing when a platform admin exists."""

    help = "Creates the platform admin from env vars if missing."

    def handle(self, *args, **options) -> None:
        if CustomUser.objects.filter(
            role=CustomUser.Role.PLATFORM_ADMIN
        ).exists():
            self.stdout.write("Owner exists.")
            return
        phone = os.environ.get("SMARTSTOCK_OWNER_PHONE", "")
        password = os.environ.get("SMARTSTOCK_OWNER_PASSWORD", "")
        if not phone or not password:
            self.stdout.write(
                "No owner: set SMARTSTOCK_OWNER_PHONE and "
                "SMARTSTOCK_OWNER_PASSWORD to create one."
            )
            return
        validate_password(password)
        CustomUser.objects.create_superuser(
            phone=phone, first_name="Сервис", last_name="Владелец",
            password=password,
        )
        self.stdout.write("Owner created.")
