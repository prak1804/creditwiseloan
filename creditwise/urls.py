from django.contrib import admin
from django.urls import include, path
from rest_framework.routers import DefaultRouter

from apps.accounts import views as auth_views
from apps.analytics import api as analytics_api
from apps.applications import public_views as public
from apps.applications.api import LoanApplicationViewSet
from apps.core import api as core_api
from apps.core import views as pages

router = DefaultRouter(trailing_slash=True)
router.register("applications", LoanApplicationViewSet, basename="api-application")

api = [
    path("health/", core_api.health, name="api-health"),
    path("dashboard/summary/", analytics_api.summary, name="api-dashboard-summary"),
    path("model/metrics/", analytics_api.model_metrics, name="api-model-metrics"),
    path("auth/me/", auth_views.me, name="api-me"),
    path("auth/token/", auth_views.obtain_token, name="api-token"),
    path("", include(router.urls)),
]

urlpatterns = [
    path("", pages.dashboard, name="dashboard"),
    path("login/", auth_views.login_view, name="login"),
    path("logout/", auth_views.logout_view, name="logout"),
    path("applications/", pages.application_list, name="application-list"),
    path("applications/new/", pages.application_new, name="application-new"),
    path("applications/<int:pk>/", pages.application_detail, name="application-detail"),
    path("applications/<int:pk>/result/", pages.prediction_result, name="prediction-result"),
    path("applications/<int:pk>/letter.pdf", pages.decision_letter, name="decision-letter"),
    path("apply/", public.apply, name="apply"),
    path("apply/submitted/", public.apply_done, name="apply-done"),
    path("apply/status/", public.status, name="apply-status"),
    path("apply/letter/<str:token>/", public.applicant_letter, name="apply-letter"),
    path("reviews/", pages.review_queue, name="review-queue"),
    path("analytics/", pages.analytics, name="analytics"),
    path("api-reference/", pages.api_docs, name="api-reference"),
    path("admin/", admin.site.urls),
    path("api/", include(api)),
]

handler404 = "apps.core.views.error_404"
handler500 = "apps.core.views.error_500"
handler403 = "apps.core.views.error_403"
admin.site.site_header = "CreditWise administration"
admin.site.site_title = "CreditWise admin"
