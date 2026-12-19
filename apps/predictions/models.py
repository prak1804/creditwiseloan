from django.conf import settings
from django.db import models
from django.db.models import Q


class Prediction(models.Model):
    """One model run for an application. Every run is kept (prediction history)."""

    class Recommendation(models.TextChoices):
        APPROVE = "APPROVE", "Recommend approval"
        REJECT = "REJECT", "Recommend rejection"

    application = models.ForeignKey("applications.LoanApplication", on_delete=models.CASCADE, related_name="predictions")
    recommendation = models.CharField(max_length=8, choices=Recommendation.choices)
    score = models.FloatField(help_text="Model score in [0,1]; see model metadata for calibration assessment")
    threshold = models.FloatField()
    model_name = models.CharField(max_length=64)
    model_version = models.CharField(max_length=32, db_index=True)
    explanation = models.JSONField(default=dict, blank=True)
    input_snapshot = models.JSONField(default=dict, help_text="Exact feature values sent to the model")
    latency_ms = models.PositiveIntegerField(default=0)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="predictions", null=True, blank=True,
                                   help_text="Empty when run automatically on a self-service submission")
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ["-created_at", "-id"]
        indexes = [models.Index(fields=["application", "-created_at"]), models.Index(fields=["recommendation"])]
        constraints = [
            models.CheckConstraint(condition=Q(score__gte=0) & Q(score__lte=1), name="pred_score_range"),
            models.CheckConstraint(condition=Q(threshold__gt=0) & Q(threshold__lt=1), name="pred_threshold_range"),
            models.CheckConstraint(condition=Q(recommendation__in=["APPROVE", "REJECT"]), name="pred_recommendation_valid"),
        ]

    def __str__(self):
        return f"{self.application.reference}: {self.recommendation} ({self.score:.2f}) v{self.model_version}"
