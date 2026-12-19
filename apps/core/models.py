from django.conf import settings
from django.db import models


class AuditEvent(models.Model):
    """Append-only audit trail of everything that happens to an application."""

    class Action(models.TextChoices):
        CREATED = "CREATED", "Application submitted"
        PREDICTED = "PREDICTED", "Model recommendation generated"
        REVIEWED = "REVIEWED", "Human decision recorded"
        OVERRIDDEN = "OVERRIDDEN", "Decision overridden by admin"
        NOTIFIED = "NOTIFIED", "Applicant notified"

    application = models.ForeignKey("applications.LoanApplication", on_delete=models.CASCADE, related_name="audit_events")
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="audit_events", null=True, blank=True,
                              help_text="Empty for actions by the applicant or the system")
    action = models.CharField(max_length=12, choices=Action.choices, db_index=True)
    details = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ["-created_at", "-id"]
        indexes = [models.Index(fields=["application", "-created_at"])]

    def __str__(self):
        return f"{self.created_at:%Y-%m-%d %H:%M} {self.action} {self.application_id}"
