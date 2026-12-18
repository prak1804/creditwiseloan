"""Workflow services. Every state change is transactional and writes an audit event, so the
application, prediction and review records always stay consistent."""
from django.db import transaction

from apps.core.models import AuditEvent
from apps.ml_service import service as ml
from apps.predictions.models import Prediction
from apps.reviews.models import Review

from .models import LoanApplication


class WorkflowError(Exception):
    def __init__(self, message, status=409):
        super().__init__(message)
        self.status = status


@transaction.atomic
def create_application(user, **data) -> LoanApplication:
    app = LoanApplication.objects.create(created_by=user, **data)
    AuditEvent.objects.create(application=app, actor=user, action=AuditEvent.Action.CREATED, details={"source": app.source})
    return app


def run_prediction(app: LoanApplication, user) -> Prediction:
    features = app.to_model_input()
    result = ml.predict(features)  # may raise ModelUnavailable (→ 503)
    with transaction.atomic():
        app = LoanApplication.objects.select_for_update().get(pk=app.pk)
        pred = Prediction.objects.create(
            application=app, recommendation=result["recommendation"], score=result["score"], threshold=result["threshold"],
            model_name=result["model_name"], model_version=result["model_version"], explanation=result["explanation"],
            input_snapshot=features, latency_ms=result["latency_ms"], created_by=user)
        if app.status == LoanApplication.Status.SUBMITTED:
            app.status = LoanApplication.Status.PENDING_REVIEW
            app.save(update_fields=["status", "updated_at"])
        AuditEvent.objects.create(application=app, actor=user, action=AuditEvent.Action.PREDICTED,
                                  details={"prediction_id": pred.pk, "recommendation": pred.recommendation,
                                           "score": round(pred.score, 4), "model_version": pred.model_version})
    return pred


def record_review(app: LoanApplication, user, decision: str, notes: str) -> Review:
    from apps.accounts.permissions import can_review
    with transaction.atomic():
        app = LoanApplication.objects.select_for_update().get(pk=app.pk)
        ok, reason = can_review(user, app)
        if not ok:
            raise WorkflowError(reason, status=403 if "Admin" in reason else 409)
        pred = app.latest_prediction
        if pred is None:
            raise WorkflowError("A model recommendation is required before a human review can be recorded.")
        is_override = app.status in (LoanApplication.Status.APPROVED, LoanApplication.Status.REJECTED)
        agrees = (decision == Review.Decision.APPROVED) == (pred.recommendation == Prediction.Recommendation.APPROVE)
        review = Review.objects.create(application=app, prediction=pred, reviewer=user, decision=decision, notes=notes.strip(),
                                       agrees_with_model=agrees, is_override=is_override)
        app.status = decision  # APPROVED / REJECTED share values with LoanApplication.Status
        app.save(update_fields=["status", "updated_at"])
        AuditEvent.objects.create(application=app, actor=user,
                                  action=AuditEvent.Action.OVERRIDDEN if is_override else AuditEvent.Action.REVIEWED,
                                  details={"review_id": review.pk, "decision": decision, "agrees_with_model": agrees, "prediction_id": pred.pk})
    return review
