from django.conf import settings
from django.core.mail import send_mail
from django.core.management.base import BaseCommand

from classroom.models import Institution


class Command(BaseCommand):
    help = (
        "Tell the administrator which institutions' subscription years end "
        "within 90 days. Run daily. Each institution is reported once for each "
        "year, by email to ADMIN_EMAIL when a mail server is set. The same list "
        "is always shown on the front page of administration."
    )

    def handle(self, **options):
        due = [s for s in Institution.ending_soon() if s.renewal_noticed != s.subscription_ends]
        if not due:
            self.stdout.write("No new subscription is within 90 days of its end.")
            return
        lines = []
        for s in due:
            if s.auto_renew:
                what = "renews automatically for another 365 days"
            elif s.days_left >= 0:
                what = "automatic renewal is OFF: access will pause after this date"
            else:
                what = "automatic renewal is OFF: access is paused"
            lines.append(
                "- %s: year ends %s (%s). It %s."
                % (
                    s.name,
                    s.subscription_ends.strftime("%-d %B %Y"),
                    "%d days left" % s.days_left if s.days_left >= 0 else "ended",
                    what,
                )
            )
        body = (
            "These Learn App subscriptions end within %d days:\n\n%s\n\n"
            "To renew one now, or to switch automatic renewal on or off, open "
            "https://%s/admin/classroom/institution/\n\nLearn App\n"
            % (Institution.NOTICE_DAYS, "\n".join(lines), settings.SITE_HOST or "www.learn.newsoftplc.net")
        )
        self.stdout.write(body)
        if not settings.EMAIL_HOST:
            self.stdout.write(
                "No mail server is set, so no email was sent. The list is on the "
                "front page of administration."
            )
            return
        send_mail(
            "Learn App: %d subscription%s ending within %d days"
            % (len(due), "" if len(due) == 1 else "s", Institution.NOTICE_DAYS),
            body,
            None,
            [settings.ADMIN_EMAIL],
        )
        for s in due:
            s.renewal_noticed = s.subscription_ends
            s.save(update_fields=["renewal_noticed"])
        self.stdout.write("Sent to %s." % settings.ADMIN_EMAIL)
