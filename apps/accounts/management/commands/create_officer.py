"""Create a Loan Officer account. Password is read from --password or the OFFICER_PASSWORD env var."""
import os

from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.core.management.base import BaseCommand, CommandError

from apps.accounts.models import User


class Command(BaseCommand):
    help = "Create (or skip if existing) a Loan Officer user."

    def add_arguments(self, p):
        p.add_argument("email"); p.add_argument("--name", default="Loan Officer"); p.add_argument("--password")

    def handle(self, email, name, password, **_):
        password = password or os.environ.get("OFFICER_PASSWORD")
        if not password:
            raise CommandError("Provide --password or OFFICER_PASSWORD")
        email = email.lower()
        if User.objects.filter(email=email).exists():
            self.stdout.write(f"create_officer: {email} already exists."); return
        try:
            validate_password(password, User(email=email, full_name=name))
        except ValidationError as e:
            raise CommandError(" ".join(e.messages))
        User.objects.create_user(email=email, password=password, full_name=name, role=User.Role.OFFICER)
        self.stdout.write(self.style.SUCCESS(f"create_officer: created {email}"))
