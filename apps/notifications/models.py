from django.db import models


class Notification(models.Model):
    """Outbox record of every email sent (or attempted) to an applicant, so staff can see what
    the applicant was told even when no real mail provider is configured."""

    class Kind(models.TextChoices):
        RECEIVED = "RECEIVED", "Application received"
        DECISION = "DECISION", "Decision"

    class Status(models.TextChoices):
        SENT = "SENT", "Sent"
        LOGGED = "LOGGED", "Logged only (no mail provider configured)"
        FAILED = "FAILED", "Failed"

    application = models.ForeignKey("applications.LoanApplication", on_delete=models.CASCADE, related_name="notifications")
    kind = models.CharField(max_length=10, choices=Kind.choices)
    recipient = models.EmailField()
    subject = models.CharField(max_length=200)
    body = models.TextField()
    status = models.CharField(max_length=8, choices=Status.choices)
    error = models.CharField(max_length=500, blank=True)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ["-created_at", "-id"]
        indexes = [models.Index(fields=["application", "-created_at"])]
        constraints = [models.CheckConstraint(condition=models.Q(status__in=["SENT", "LOGGED", "FAILED"]), name="notification_status_valid")]

    def __str__(self):
        return f"{self.get_kind_display()} → {self.recipient} ({self.status})"
