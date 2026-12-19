"""Email backend for Brevo's HTTPS API, using only the standard library.

Railway blocks outbound SMTP on its Free, Trial and Hobby plans, so a deployment there needs an
HTTP email API. Brevo's free tier needs no card. Set EMAIL_BACKEND to
"apps.notifications.backends.BrevoEmailBackend", BREVO_API_KEY, and DEFAULT_FROM_EMAIL to a sender
address verified in Brevo."""
import json
import urllib.request
from email.utils import parseaddr

from django.conf import settings
from django.core.mail.backends.base import BaseEmailBackend

API_URL = "https://api.brevo.com/v3/smtp/email"


class BrevoEmailBackend(BaseEmailBackend):
    def send_messages(self, email_messages):
        sent = 0
        for msg in email_messages:
            name, address = parseaddr(msg.from_email or settings.DEFAULT_FROM_EMAIL)
            payload = {
                "sender": {"email": address, "name": name or "CreditWise"},
                "to": [{"email": r} for r in msg.recipients()],
                "subject": msg.subject,
                "textContent": msg.body,
            }
            req = urllib.request.Request(API_URL, data=json.dumps(payload).encode(), method="POST", headers={
                "api-key": settings.BREVO_API_KEY, "content-type": "application/json", "accept": "application/json"})
            try:
                with urllib.request.urlopen(req, timeout=10) as resp:
                    if 200 <= resp.status < 300:
                        sent += 1
            except Exception:
                if not self.fail_silently:
                    raise
        return sent
