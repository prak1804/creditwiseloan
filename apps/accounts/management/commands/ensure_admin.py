"""Secure initial admin creation from environment variables (idempotent).

    DJANGO_ADMIN_EMAIL=... DJANGO_ADMIN_PASSWORD=... python manage.py ensure_admin

The password is validated with Django's password validators and stored only as a hash.
If the variables are absent the command does nothing (no default credentials exist)."""
import os

from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.core.management.base import BaseCommand, CommandError

from apps.accounts.models import User


class Command(BaseCommand):
    help = "Create the initial admin from DJANGO_ADMIN_EMAIL / DJANGO_ADMIN_PASSWORD if it does not exist."

    def handle(self, *args, **opts):
        email = os.environ.get("DJANGO_ADMIN_EMAIL", "").strip().lower()
        password = os.environ.get("DJANGO_ADMIN_PASSWORD", "")
        name = os.environ.get("DJANGO_ADMIN_NAME", "CreditWise Admin")
        if not email or not password:
            self.stdout.write("ensure_admin: DJANGO_ADMIN_EMAIL/DJANGO_ADMIN_PASSWORD not set; skipping.")
            return
        if User.objects.filter(email=email).exists():
            self.stdout.write(f"ensure_admin: admin {email} already exists.")
            return
        try:
            validate_password(password, User(email=email, full_name=name))
        except ValidationError as e:
            raise CommandError("Admin password rejected: " + " ".join(e.messages))
        User.objects.create_superuser(email=email, password=password, full_name=name)
        self.stdout.write(self.style.SUCCESS(f"ensure_admin: created admin {email}"))
