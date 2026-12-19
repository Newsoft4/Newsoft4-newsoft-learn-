from datetime import timedelta

from django.core.management.base import BaseCommand
from django.db.models import Max
from django.utils import timezone

from classroom.models import AuditEvent, Invitation, Progress, Thread, audit


class Command(BaseCommand):
    help = (
        "Apply the agreed retention schedule. Lists what would be removed; "
        "add --apply to delete. Take a backup first."
    )

    def add_arguments(self, parser):
        parser.add_argument("--days", type=int, required=True)
        parser.add_argument("--apply", action="store_true")

    def handle(self, days, apply, **options):
        if days < 30:
            self.stderr.write("Use a retention period of at least 30 days.")
            return
        cutoff = timezone.now() - timedelta(days=days)
        threads = Thread.objects.annotate(last=Max("messages__sent")).filter(
            last__lt=cutoff
        )
        progress = Progress.objects.filter(touched__lt=cutoff, student__is_active=False)
        events = AuditEvent.objects.filter(when__lt=cutoff)
        found = (threads.count(), progress.count(), events.count())
        self.stdout.write(
            "Older than %d days: %d conversations, %d reading positions of "
            "deactivated accounts, %d audit events." % ((days,) + found)
        )
        if not apply:
            self.stdout.write("Nothing was deleted. Add --apply to delete.")
            return
        threads.delete()
        Invitation.objects.filter(expires__lt=cutoff).delete()
        progress.delete()
        events.delete()
        audit(None, "retention_applied", "%d days: %d/%d/%d" % ((days,) + found))
        self.stdout.write("Deleted.")
