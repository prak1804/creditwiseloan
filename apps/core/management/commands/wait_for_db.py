"""Block until the configured database accepts connections (used by the container entrypoint)."""
import time

from django.core.management.base import BaseCommand, CommandError
from django.db import connections
from django.db.utils import OperationalError


class Command(BaseCommand):
    help = "Wait for the default database to become available."

    def add_arguments(self, p):
        p.add_argument("--timeout", type=int, default=120)

    def handle(self, timeout, **_):
        deadline = time.monotonic() + timeout
        while True:
            try:
                connections["default"].ensure_connection()
                self.stdout.write(self.style.SUCCESS(f"database ready ({connections['default'].vendor})"))
                return
            except OperationalError as exc:
                if time.monotonic() > deadline:
                    raise CommandError(f"database unavailable after {timeout}s: {exc}")
                self.stdout.write("database not ready, retrying in 2s…")
                connections["default"].close()
                time.sleep(2)
