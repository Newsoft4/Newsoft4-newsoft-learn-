import os

from django.contrib.auth.password_validation import validate_password
from django.core.management.base import BaseCommand, CommandError

from classroom.models import Person


class Command(BaseCommand):
    help = "Create the first administrator once from temporary environment secrets."

    def handle(self, **options):
        if Person.objects.filter(is_superuser=True).exists():
            return
        username = os.environ.get("INITIAL_ADMIN", "").strip()
        password = os.environ.get("INITIAL_PASSWORD", "")
        if not username or len(password) < 18:
            raise CommandError(
                "Set INITIAL_ADMIN and INITIAL_PASSWORD (18+ characters) for first startup."
            )
        u = Person(
            username=username, is_staff=True, is_superuser=True, must_change=True
        )
        validate_password(password, u)
        u.set_password(password)
        u.full_clean()
        u.save()
        self.stdout.write(
            "Administrator created. Sign in, choose a new password, then remove the bootstrap secrets."
        )
