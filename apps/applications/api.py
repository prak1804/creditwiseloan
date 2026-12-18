import logging

from django.db.models import OuterRef, Q, Subquery
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import mixins, status, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle

from apps.ml_service.service import ModelUnavailable
from apps.predictions.models import Prediction

from .models import LoanApplication
from .serializers import (AuditEventSerializer, LoanApplicationSerializer, PredictionSerializer, ReviewCreateSerializer,
                          ReviewSerializer)
from .services import WorkflowError, create_application, record_review, run_prediction

log = logging.getLogger("creditwise.api")


def _error(code, message, http):
    return Response({"error": {"code": code, "message": message, "details": {}}}, status=http)


class PredictThrottle(ScopedRateThrottle):
    scope = "predict"


@extend_schema(tags=["applications"])
class LoanApplicationViewSet(mixins.CreateModelMixin, mixins.ListModelMixin, mixins.RetrieveModelMixin, viewsets.GenericViewSet):
    """Loan applications. List supports `search`, `status`, `recommendation`, `loan_purpose`, `property_area`, `ordering`."""
    serializer_class = LoanApplicationSerializer
    search_fields = ["reference", "applicant_name", "applicant_email"]
    ordering_fields = ["submitted_at", "loan_amount", "credit_score", "applicant_name", "status"]

    def get_queryset(self):
        latest = Prediction.objects.filter(application=OuterRef("pk")).order_by("-created_at", "-id")
        qs = (LoanApplication.objects.select_related("created_by")
              .prefetch_related("predictions", "reviews__reviewer")
              .annotate(latest_recommendation=Subquery(latest.values("recommendation")[:1])))
        p = self.request.query_params
        if p.get("status"):
            qs = qs.filter(status__in=p["status"].split(","))
        if p.get("recommendation"):
            qs = qs.filter(latest_recommendation=p["recommendation"])
        if p.get("loan_purpose"):
            qs = qs.filter(loan_purpose=p["loan_purpose"])
        if p.get("property_area"):
            qs = qs.filter(property_area=p["property_area"])
        if p.get("source"):
            qs = qs.filter(source=p["source"])
        return qs

    @extend_schema(parameters=[OpenApiParameter("status", str, description="Comma-separated statuses"),
                               OpenApiParameter("recommendation", str, enum=["APPROVE", "REJECT"]),
                               OpenApiParameter("loan_purpose", str), OpenApiParameter("property_area", str), OpenApiParameter("source", str)])
    def list(self, request, *args, **kwargs):
        return super().list(request, *args, **kwargs)

    def perform_create(self, serializer):
        serializer.instance = create_application(self.request.user, **serializer.validated_data)

    @extend_schema(request=None, responses={201: PredictionSerializer}, summary="Run the trained model on this application")
    @action(detail=True, methods=["post"], throttle_classes=[PredictThrottle])
    def predict(self, request, pk=None):
        app = self.get_object()
        try:
            pred = run_prediction(app, request.user)
        except ModelUnavailable as exc:
            log.error("prediction unavailable: %s", exc)
            return _error("model_unavailable", "The prediction model is currently unavailable.", status.HTTP_503_SERVICE_UNAVAILABLE)
        return Response(PredictionSerializer(pred).data, status=status.HTTP_201_CREATED)

    @extend_schema(responses=PredictionSerializer, summary="Latest model recommendation")
    @action(detail=True, methods=["get"])
    def prediction(self, request, pk=None):
        pred = self.get_object().latest_prediction
        if pred is None:
            return _error("not_found", "No prediction has been generated for this application yet.", status.HTTP_404_NOT_FOUND)
        return Response(PredictionSerializer(pred).data)

    @extend_schema(responses=PredictionSerializer(many=True), summary="Prediction history")
    @action(detail=True, methods=["get"])
    def predictions(self, request, pk=None):
        return Response(PredictionSerializer(self.get_object().predictions.select_related("created_by").all(), many=True).data)

    @extend_schema(request=ReviewCreateSerializer, responses={201: ReviewSerializer}, summary="Record the final human decision")
    @action(detail=True, methods=["post"])
    def review(self, request, pk=None):
        app = self.get_object()
        s = ReviewCreateSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        try:
            rv = record_review(app, request.user, s.validated_data["decision"], s.validated_data["notes"])
        except WorkflowError as exc:
            return _error("forbidden" if exc.status == 403 else "conflict", str(exc), exc.status)
        return Response(ReviewSerializer(rv).data, status=status.HTTP_201_CREATED)

    @extend_schema(responses=ReviewSerializer(many=True), summary="Review history")
    @action(detail=True, methods=["get"])
    def reviews(self, request, pk=None):
        return Response(ReviewSerializer(self.get_object().reviews.select_related("reviewer").all(), many=True).data)

    @extend_schema(responses=AuditEventSerializer(many=True), summary="Audit trail")
    @action(detail=True, methods=["get"])
    def audit(self, request, pk=None):
        return Response(AuditEventSerializer(self.get_object().audit_events.select_related("actor").all(), many=True).data)
