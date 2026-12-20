from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

from classroom.models import Department, Faculty, Institution, Invitation, Person


class Command(BaseCommand):
    help = (
        "Print a single-use invitation link, for example for the first administrator."
    )

    def add_arguments(self, parser):
        parser.add_argument(
            "--role",
            choices=["admin", "institution", "dean", "hod", "lecturer", "student"],
            required=True,
        )
        parser.add_argument("--institution", help="Institution name (created if new).")
        parser.add_argument("--faculty", help="Faculty name (created if new).")
        parser.add_argument("--department", help="Department name (created if new).")
        parser.add_argument("--name", default="")
        parser.add_argument("--email", default="")
        parser.add_argument(
            "--first-admin",
            action="store_true",
            help="Do nothing when an administrator already exists.",
        )

    def handle(
        self, role, institution, faculty, department, name, email, first_admin,
        **options
    ):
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
        dept = None
        if role == "hod" and not department:
            raise CommandError("Give --department for a Head of Department.")
        fac = None
        if role == "dean" and not faculty:
            raise CommandError("Give --faculty for a Dean of Faculty.")
        if org and faculty and role in ("dean", "hod"):
            fac, _ = Faculty.objects.get_or_create(
                institution=org, name=faculty.strip()
            )
        if org and department and role in ("hod", "lecturer"):
            dept, _ = Department.objects.get_or_create(
                institution=org, name=department.strip()
            )
            if fac and not dept.faculty_id:
                dept.faculty = fac
                dept.save(update_fields=["faculty"])
        if role == "admin" and first_admin and not email:
            # The first administrator account belongs to this address.
            email = settings.ADMIN_EMAIL
        invite, token = Invitation.issue(
            role=role,
            institution=org,
            faculty=fac if role == "dean" else None,
            department=dept,
            name=name,
            email=email,
        )
        host = settings.SITE_HOST or "www.learn.newsoftplc.net"
        link = "https://%s/invite/%s/" % (host, token)
        from classroom.views import send_invitation

        sent = send_invitation(invite, link)
        self.stdout.write(
            "\n%s invitation%s, valid for %d days, single use:\n\n  %s\n%s"
            % (
                invite.get_role_display(),
                " for " + email if email else "",
                Invitation.DAYS,
                link,
                "\nIt was also emailed to %s.\n" % email if sent else "",
            )
        )
