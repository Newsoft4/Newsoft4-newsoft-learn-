import os
import secrets

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from classroom.models import Institution, Person
from classroom.seed import sample_class


class Command(BaseCommand):
    help = "Create fictional examples in an empty development database only."

    @transaction.atomic
    def handle(self, **options):
        if settings.LIVE or Person.objects.exists() or Institution.objects.exists():
            raise CommandError("Requires a new, empty development database.")
        shared = os.environ.get("TRAINING_PASSWORD")
        sample_class(
            "Example University, Nigeria",
            password=lambda name: shared or secrets.token_urlsafe(16),
            report=(
                None
                if shared
                else lambda name, secret: self.stdout.write(f"{name}  {secret}")
            ),
        )
        self.stdout.write(
            "Training data created. Use amina and teacher1 for the messaging exercise."
        )
