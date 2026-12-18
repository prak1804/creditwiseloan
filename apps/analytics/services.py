"""Dashboard statistics computed live from database records (nothing hardcoded)."""
from collections import defaultdict
from datetime import timedelta

from django.db.models import Count, OuterRef, Q, Subquery
from django.db.models.functions import TruncDate
from django.utils import timezone

from apps.applications.models import LoanApplication
from apps.predictions.models import Prediction
from apps.reviews.models import Review

SCORE_BINS = [0, .1, .2, .3, .4, .5, .6, .7, .8, .9, 1.0001]
CREDIT_BANDS = [(300, 599, "<600"), (600, 649, "600–649"), (650, 699, "650–699"), (700, 749, "700–749"), (750, 900, "750+")]


def _with_latest():
    latest = Prediction.objects.filter(application=OuterRef("pk")).order_by("-created_at", "-id")
    return LoanApplication.objects.annotate(rec=Subquery(latest.values("recommendation")[:1]), score=Subquery(latest.values("score")[:1]))


def _group(qs, field):
    rows = qs.values(field).annotate(total=Count("id"), approve=Count("id", filter=Q(rec="APPROVE")), predicted=Count("id", filter=Q(rec__isnull=False)),
                                     human_approved=Count("id", filter=Q(status="APPROVED")), human_rejected=Count("id", filter=Q(status="REJECTED"))).order_by(field)
    out = []
    for r in rows:
        out.append({"group": r[field], "total": r["total"], "predicted": r["predicted"], "model_approve": r["approve"],
                    "model_approve_rate": round(r["approve"] / r["predicted"], 4) if r["predicted"] else None,
                    "human_approved": r["human_approved"], "human_rejected": r["human_rejected"]})
    return out


def dashboard_summary() -> dict:
    qs = _with_latest()
    status_counts = dict(LoanApplication.objects.values_list("status").annotate(n=Count("id")))
    total = sum(status_counts.values())
    rec_counts = dict(qs.exclude(rec__isnull=True).values_list("rec").annotate(n=Count("id")))
    reviews = Review.objects.all()
    latest_reviews = Review.objects.filter(pk__in=Subquery(
        Review.objects.filter(application=OuterRef("application")).order_by("-created_at", "-id").values("pk")[:1]))
    reviewed = latest_reviews.count()
    agree = latest_reviews.filter(agrees_with_model=True).count()

    scores = [s for s in qs.exclude(score__isnull=True).values_list("score", flat=True)]
    hist = [0] * (len(SCORE_BINS) - 1)
    for s in scores:
        for i in range(len(hist)):
            if SCORE_BINS[i] <= s < SCORE_BINS[i + 1]:
                hist[i] += 1; break

    credit = []
    for lo, hi, label in CREDIT_BANDS:
        sub = qs.filter(credit_score__gte=lo, credit_score__lte=hi)
        n_pred = sub.exclude(rec__isnull=True).count()
        credit.append({"group": label, "total": sub.count(), "predicted": n_pred, "model_approve": sub.filter(rec="APPROVE").count(),
                       "model_approve_rate": round(sub.filter(rec="APPROVE").count() / n_pred, 4) if n_pred else None})

    since = timezone.now() - timedelta(days=29)
    per_day = (LoanApplication.objects.filter(submitted_at__gte=since).annotate(d=TruncDate("submitted_at"))
               .values("d").annotate(n=Count("id")).order_by("d"))

    recent = list(qs.select_related("created_by").order_by("-submitted_at", "-id")[:6]
                  .values("id", "reference", "applicant_name", "loan_amount", "loan_purpose", "status", "rec", "score", "submitted_at"))

    return {
        "generated_at": timezone.now(),
        "totals": {
            "applications": total,
            "model_approve": rec_counts.get("APPROVE", 0),
            "model_reject": rec_counts.get("REJECT", 0),
            "awaiting_prediction": status_counts.get("SUBMITTED", 0),
            "pending_review": status_counts.get("PENDING_REVIEW", 0),
            "human_approved": status_counts.get("APPROVED", 0),
            "human_rejected": status_counts.get("REJECTED", 0),
            "reviews_recorded": reviews.count(),
            "overrides": reviews.filter(is_override=True).count(),
            "human_model_agreement_rate": round(agree / reviewed, 4) if reviewed else None,
            "predictions_run": Prediction.objects.count(),
        },
        "status_counts": status_counts,
        "score_histogram": {"bins": [f"{SCORE_BINS[i]:.1f}–{min(SCORE_BINS[i+1], 1):.1f}" for i in range(len(hist))], "counts": hist},
        "by_loan_purpose": _group(qs, "loan_purpose"),
        "by_property_area": _group(qs, "property_area"),
        "by_employment_status": _group(qs, "employment_status"),
        "by_gender": _group(qs, "gender"),
        "by_marital_status": _group(qs, "marital_status"),
        "by_credit_band": credit,
        "submissions_by_day": [{"date": r["d"], "count": r["n"]} for r in per_day],
        "by_source": dict(LoanApplication.objects.values_list("source").annotate(n=Count("id"))),
        "model_versions": dict(Prediction.objects.values_list("model_version").annotate(n=Count("id"))),
        "recent": recent,
    }
