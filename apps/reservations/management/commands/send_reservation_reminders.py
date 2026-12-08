# Django modules
from django.core.management.base import BaseCommand

# Project modules
from apps.reservations.services import process_due_reminders


class Command(BaseCommand):
    """Sends due "is the product still needed?" reminders. Run hourly."""

    help = 'Sends due "is the reserved product still needed?" reminders.'

    def handle(self, *args, **options) -> None:
        sent = process_due_reminders()
        self.stdout.write(f"Reminders sent: {sent}")
