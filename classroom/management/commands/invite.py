from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

from classroom.models import Institution, Invitation, Person


class Command(BaseCommand):
    help = (
        "Print a single-use invitation link, for example for the first administrator."
    )

    def add_arguments(self, parser):
        parser.add_argument(
            "--role", choices=["admin", "lecturer", "student"], required=True
        )
        parser.add_argument("--institution", help="Institution name (created if new).")
        parser.add_argument("--name", default="")
        parser.add_argument(
            "--first-admin",
            action="store_true",
            help="Do nothing when an administrator already exists.",
        )

    def handle(self, role, institution, name, first_admin, **options):
        if settings.DEMO:
            raise CommandError("Invitations are not used in demonstration mode.")
        if first_admin and (
            Person.objects.filter(is_superuser=True).exists()
            or Invitation.objects.filter(
                role="admin", used_at=None, revoked=False
            ).exists()
        ):
            return
        org = None
        if role != "admin":
            if not institution:
                raise CommandError("Give --institution for a lecturer or student.")
            org, _ = Institution.objects.get_or_create(name=institution.strip())
        invite, token = Invitation.issue(role=role, institution=org, name=name)
        host = settings.SITE_HOST or "www.learn.newsoftplc.net"
        self.stdout.write(
            "\n%s invitation, valid for %d days, single use:\n\n  https://%s/invite/%s/\n"
            % (invite.get_role_display(), Invitation.DAYS, host, token)
        )
