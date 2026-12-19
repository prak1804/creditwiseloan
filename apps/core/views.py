"""Server-rendered page shells. Data on every page is loaded from the DRF API by static/js/*.js,
so the pages and API clients use exactly the same backend logic."""
from django.contrib.auth.decorators import login_required
from django.shortcuts import get_object_or_404, render

from apps.applications import choices as C
from apps.applications.models import LoanApplication
from apps.ml_service import service as ml


@login_required
def dashboard(request):
    return render(request, "pages/dashboard.html", {"nav": "dashboard"})


@login_required
def application_list(request):
    return render(request, "pages/applications.html", {
        "nav": "applications", "statuses": LoanApplication.Status.choices, "purposes": C.LoanPurpose.choices,
        "areas": C.PropertyArea.choices, "initial_status": request.GET.get("status", "")})


@login_required
def application_new(request):
    schema = ml.metadata().get("feature_schema", {}).get("numeric", {})
    return render(request, "pages/application_form.html", {
        "nav": "new", "choices": {
            "education": C.EducationLevel.choices, "gender": C.Gender.choices, "marital": C.MaritalStatus.choices,
            "employment": C.EmploymentStatus.choices, "employer": C.EmployerCategory.choices, "area": C.PropertyArea.choices,
            "purpose": C.LoanPurpose.choices}, "loan_terms": C.LOAN_TERMS, "schema": schema})


@login_required
def application_detail(request, pk):
    app = get_object_or_404(LoanApplication, pk=pk)
    return render(request, "pages/application_detail.html", {"nav": "applications", "app": app})


@login_required
def prediction_result(request, pk):
    app = get_object_or_404(LoanApplication, pk=pk)
    return render(request, "pages/prediction_result.html", {"nav": "applications", "app": app})


@login_required
def review_queue(request):
    return render(request, "pages/review_queue.html", {"nav": "reviews"})


@login_required
def analytics(request):
    return render(request, "pages/analytics.html", {"nav": "analytics"})


@login_required
def api_docs(request):
    endpoints = [
        ("GET", "/api/health/", "Liveness and readiness: database and model status (public)"),
        ("POST", "/api/auth/token/", "Obtain an API token with email and password"),
        ("GET", "/api/auth/me/", "Current user and role"),
        ("GET", "/api/applications/", "List applications; filters: search, status, recommendation, loan_purpose, property_area, ordering, page"),
        ("POST", "/api/applications/", "Submit a new application (validated)"),
        ("GET", "/api/applications/{id}/", "Application detail with latest prediction and review"),
        ("POST", "/api/applications/{id}/predict/", "Run the trained ML pipeline and store the prediction"),
        ("GET", "/api/applications/{id}/prediction/", "Latest prediction with feature-contribution explanation"),
        ("GET", "/api/applications/{id}/predictions/", "Prediction history"),
        ("POST", "/api/applications/{id}/review/", "Record the final human decision and notes"),
        ("GET", "/api/applications/{id}/reviews/", "Review history"),
        ("GET", "/api/applications/{id}/audit/", "Audit trail"),
        ("GET", "/api/applications/{id}/notifications/", "Emails sent to the applicant (outbox)"),
        ("GET", "/applications/{id}/letter.pdf", "Decision letter PDF (after a final decision; staff session)"),
        ("GET", "/api/dashboard/summary/", "Live dashboard statistics from the database"),
        ("GET", "/api/model/metrics/", "Evaluation metrics, model comparison, feature importance, fairness"),
    ]
    return render(request, "pages/api_docs.html", {"nav": "api", "endpoints": endpoints})


def error_404(request, exception=None):
    return render(request, "errors/404.html", status=404)


def error_500(request):
    return render(request, "errors/500.html", status=500)


def error_403(request, exception=None):
    return render(request, "errors/403.html", status=403)


@login_required
def decision_letter(request, pk):
    from apps.applications.public_views import _pdf_response
    return _pdf_response(get_object_or_404(LoanApplication, pk=pk))
