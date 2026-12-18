from django.conf import settings
from django.db import models
from django.db.models import Q


class Review(models.Model):
    """The final human decision. The latest review determines the application's status."""

    class Decision(models.TextChoices):
        APPROVED = "APPROVED", "Approve"
        REJECTED = "REJECTED", "Reject"

    application = models.ForeignKey("applications.LoanApplication", on_delete=models.CASCADE, related_name="reviews")
    prediction = models.ForeignKey("predictions.Prediction", on_delete=models.PROTECT, related_name="reviews",
                                   help_text="The model recommendation the reviewer saw")
    reviewer = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="reviews")
    decision = models.CharField(max_length=10, choices=Decision.choices)
    notes = models.TextField(max_length=4000)
    agrees_with_model = models.BooleanField()
    is_override = models.BooleanField(default=False, help_text="Admin change to an earlier final decision")
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ["-created_at", "-id"]
        indexes = [models.Index(fields=["application", "-created_at"]), models.Index(fields=["decision"])]
        constraints = [models.CheckConstraint(condition=Q(decision__in=["APPROVED", "REJECTED"]), name="review_decision_valid")]

    def __str__(self):
        return f"{self.application.reference}: {self.decision} by {self.reviewer_id}"
