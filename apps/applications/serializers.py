from decimal import Decimal

from django.urls import reverse
from rest_framework import serializers

from apps.core.models import AuditEvent
from apps.notifications.models import Notification
from apps.predictions.models import Prediction
from apps.reviews.models import Review

from .choices import LOAN_TERMS
from .models import LoanApplication


class PredictionSerializer(serializers.ModelSerializer):
    created_by = serializers.SerializerMethodField()
    recommendation_display = serializers.CharField(source="get_recommendation_display", read_only=True)

    class Meta:
        model = Prediction
        fields = ["id", "application", "recommendation", "recommendation_display", "score", "threshold", "model_name",
                  "model_version", "explanation", "input_snapshot", "latency_ms", "created_by", "created_at"]
        read_only_fields = fields

    def get_created_by(self, obj):
        return obj.created_by.full_name if obj.created_by else "Automatic (on submission)"


class PredictionSummarySerializer(serializers.ModelSerializer):
    class Meta:
        model = Prediction
        fields = ["id", "recommendation", "score", "model_version", "created_at"]


class ReviewSerializer(serializers.ModelSerializer):
    reviewer = serializers.CharField(source="reviewer.full_name", read_only=True)
    reviewer_role = serializers.CharField(source="reviewer.get_role_display", read_only=True)

    class Meta:
        model = Review
        fields = ["id", "application", "prediction", "reviewer", "reviewer_role", "decision", "notes", "agrees_with_model", "is_override", "created_at"]
        read_only_fields = fields


class ReviewCreateSerializer(serializers.Serializer):
    decision = serializers.ChoiceField(choices=Review.Decision.choices)
    notes = serializers.CharField(min_length=10, max_length=4000, trim_whitespace=True,
                                  error_messages={"min_length": "Please add review notes of at least 10 characters explaining the decision."})


class AuditEventSerializer(serializers.ModelSerializer):
    actor = serializers.SerializerMethodField()
    action_display = serializers.CharField(source="get_action_display", read_only=True)

    class Meta:
        model = AuditEvent
        fields = ["id", "action", "action_display", "actor", "details", "created_at"]

    def get_actor(self, obj):
        if obj.actor:
            return obj.actor.full_name
        return "Applicant" if obj.action == AuditEvent.Action.CREATED else "System"


class NotificationSerializer(serializers.ModelSerializer):
    kind_display = serializers.CharField(source="get_kind_display", read_only=True)
    status_display = serializers.CharField(source="get_status_display", read_only=True)

    class Meta:
        model = Notification
        fields = ["id", "kind", "kind_display", "recipient", "subject", "body", "status", "status_display", "error", "created_at"]
        read_only_fields = fields


class LoanApplicationSerializer(serializers.ModelSerializer):
    status_display = serializers.CharField(source="get_status_display", read_only=True)
    source_display = serializers.CharField(source="get_source_display", read_only=True)
    created_by = serializers.SerializerMethodField()
    letter_url = serializers.SerializerMethodField()
    latest_prediction = serializers.SerializerMethodField()
    latest_review = serializers.SerializerMethodField()
    total_income = serializers.DecimalField(max_digits=14, decimal_places=2, read_only=True)
    loan_term = serializers.ChoiceField(choices=[(t, f"{t} months") for t in LOAN_TERMS])
    dti_ratio = serializers.DecimalField(max_digits=4, decimal_places=3, min_value=Decimal("0"), max_value=Decimal("1"))

    class Meta:
        model = LoanApplication
        fields = ["id", "reference", "applicant_name", "applicant_email",
                  "applicant_income", "coapplicant_income", "employment_status", "employer_category", "age", "marital_status",
                  "dependents", "education_level", "gender", "property_area", "credit_score", "existing_loans", "dti_ratio",
                  "savings", "collateral_value", "loan_amount", "loan_term", "loan_purpose",
                  "status", "status_display", "source", "source_display", "source_applicant_id", "created_by", "submitted_at",
                  "updated_at", "total_income", "letter_url", "latest_prediction", "latest_review"]
        read_only_fields = ["id", "reference", "status", "source", "source_applicant_id", "created_by", "submitted_at", "updated_at"]

    def get_created_by(self, obj):
        return obj.created_by.full_name if obj.created_by else "the applicant (self-service)"

    def get_letter_url(self, obj):
        if obj.status in (LoanApplication.Status.APPROVED, LoanApplication.Status.REJECTED):
            return reverse("decision-letter", args=[obj.pk])
        return None

    def get_latest_prediction(self, obj):
        p = obj.latest_prediction
        return PredictionSummarySerializer(p).data if p else None

    def get_latest_review(self, obj):
        r = obj.latest_review
        return {"decision": r.decision, "reviewer": r.reviewer.full_name, "created_at": r.created_at} if r else None

    def validate_applicant_name(self, v):
        v = " ".join(v.split())
        if len(v) < 2:
            raise serializers.ValidationError("Enter the applicant's full name.")
        return v

    def validate(self, attrs):
        if attrs.get("employment_status") == "Unemployed" and attrs.get("employer_category") not in (None, "Unemployed"):
            # Allowed (the training data contains such rows) but surfaced to the officer via the audit trail.
            pass
        if attrs.get("loan_amount") is not None and attrs["loan_amount"] <= 0:
            raise serializers.ValidationError({"loan_amount": "Loan amount must be positive."})
        return attrs
