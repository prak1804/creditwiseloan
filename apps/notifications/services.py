"""Applicant emails. Each message is stored in the Notification outbox and the audit trail.
Without a configured mail provider the console backend is used and the status is LOGGED."""
import logging

from django.conf import settings
from django.core.mail import send_mail
from django.template.loader import render_to_string
from django.urls import reverse

from apps.core.models import AuditEvent

from .models import Notification

log = logging.getLogger("creditwise.notifications")
CONSOLE_BACKENDS = ("django.core.mail.backends.console.EmailBackend", "django.core.mail.backends.locmem.EmailBackend",
                    "django.core.mail.backends.dummy.EmailBackend")


def status_url():
    return settings.SITE_URL.rstrip("/") + reverse("apply-status")


def _send(app, kind, subject, template, context):
    if not app.applicant_email:
        return None
    body = render_to_string(template, {"app": app, "status_url": status_url(), **context})
    status, error = Notification.Status.SENT, ""
    try:
        send_mail(subject, body, settings.DEFAULT_FROM_EMAIL, [app.applicant_email], fail_silently=False)
        if settings.EMAIL_BACKEND in CONSOLE_BACKENDS:
            status = Notification.Status.LOGGED
    except Exception as exc:  # a mail failure must never break the loan workflow
        log.warning("email to applicant failed for %s: %s", app.reference, exc)
        status, error = Notification.Status.FAILED, str(exc)[:500]
    note = Notification.objects.create(application=app, kind=kind, recipient=app.applicant_email, subject=subject,
                                       body=body, status=status, error=error)
    AuditEvent.objects.create(application=app, actor=None, action=AuditEvent.Action.NOTIFIED,
                              details={"notification_id": note.pk, "kind": kind, "status": status})
    return note


def notify_received(app):
    return _send(app, Notification.Kind.RECEIVED, f"We've received your loan application {app.reference}",
                 "emails/received.txt", {})


def notify_decision(app, decision):
    word = "approved" if decision == "APPROVED" else "not approved"
    return _send(app, Notification.Kind.DECISION, f"Decision on your loan application {app.reference}",
                 "emails/decision.txt", {"approved": decision == "APPROVED", "word": word})
