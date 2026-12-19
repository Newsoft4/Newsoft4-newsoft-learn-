import sqlite3
from datetime import date
from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError


class Command(BaseCommand):
    help = (
        "Copy the SQLite database safely to data/backups and keep the newest "
        "copies. With PostgreSQL use pg_dump instead."
    )

    def add_arguments(self, parser):
        parser.add_argument("--keep", type=int, default=14)

    def handle(self, keep, **options):
        db = settings.DATABASES["default"]
        if "sqlite" not in db["ENGINE"]:
            raise CommandError("This database is not SQLite. Use pg_dump.")
        source = Path(db["NAME"])
        folder = source.parent / "backups"
        folder.mkdir(mode=0o700, exist_ok=True)
        target = folder / f"learn-{date.today().isoformat()}.sqlite3"
        # The backup API gives a consistent copy while the service is running.
        with sqlite3.connect(source) as live, sqlite3.connect(target) as copy:
            live.backup(copy)
        target.chmod(0o600)
        for old in sorted(folder.glob("learn-*.sqlite3"))[: -max(keep, 1)]:
            old.unlink()
        self.stdout.write(f"Backup written to {target}")
