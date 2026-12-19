"""Public pages for applicants: apply online, check status, download the decision letter.
Applicants never see the model's score or recommendation, only the officer's decision."""
from django.contrib import messages
from django.core import signing
from django.core.cache import cache
from django.http import Http404, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_http_methods

from apps.accounts.views import _client_ip
from apps.letters.letter import decision_letter

from . import choices as C
from .forms import SelfServiceApplicationForm, StatusLookupForm
from .models import LoanApplication
from .services import submit_self_service

SUBMIT_LIMIT, LOOKUP_LIMIT, WINDOW = 5, 20, 3600
LETTER_SALT, LETTER_MAX_AGE = "creditwise.letter", 7 * 24 * 3600


def _limited(request, bucket, limit):
    key = f"public:{bucket}:{_client_ip(request)}"
    count = cache.get(key, 0)
    if count >= limit:
        return True
    cache.set(key, count + 1, WINDOW)
    return False


def form_choices():
    return {"education": C.EducationLevel.choices, "gender": C.Gender.choices, "marital": C.MaritalStatus.choices,
            "employment": C.EmploymentStatus.choices, "employer": C.EmployerCategory.choices, "area": C.PropertyArea.choices,
            "purpose": C.LoanPurpose.choices, "terms": [(t, f"{t} months") for t in C.LOAN_TERMS]}


@never_cache
@require_http_methods(["GET", "POST"])
def apply(request):
    form = SelfServiceApplicationForm(request.POST or None)
    status = 200
    if request.method == "POST":
        if form.data.get("website"):  # honeypot filled: pretend success without saving
            return redirect("apply-done")
        if _limited(request, "apply", SUBMIT_LIMIT):
            form.add_error(None, "Too many applications from this connection. Please try again in an hour.")
            status = 429
        elif form.is_valid():
            data = {k: v for k, v in form.cleaned_data.items() if k not in ("consent", "website")}
            app = submit_self_service(data)
            request.session["submitted_reference"] = app.reference
            return redirect("apply-done")
        else:
            status = 400
    return render(request, "public/apply.html", {"form": form, "choices": form_choices(), "pub_nav": "apply"}, status=status)


@never_cache
def apply_done(request):
    ref = request.session.pop("submitted_reference", None)
    if not ref:
        return redirect("apply")
    app = LoanApplication.objects.filter(reference=ref).first()
    return render(request, "public/apply_done.html", {"app": app})


def letter_token(app):
    return signing.dumps({"id": app.pk}, salt=LETTER_SALT)


@never_cache
@require_http_methods(["GET", "POST"])
def status(request):
    form = StatusLookupForm(request.POST or None)
    app, http_status = None, 200
    if request.method == "POST":
        if _limited(request, "lookup", LOOKUP_LIMIT):
            form.add_error(None, "Too many lookups from this connection. Please try again in an hour.")
            http_status = 429
        elif form.is_valid():
            app = (LoanApplication.objects.filter(reference=form.cleaned_data["reference"],
                                                  applicant_email__iexact=form.cleaned_data["email"]).first())
            if app is None:  # same message whether the reference or the email is wrong
                form.add_error(None, "We couldn't find an application with that reference and email address.")
                http_status = 404
    letter_url = None
    if app and app.status in ("APPROVED", "REJECTED") and app.latest_review:
        letter_url = reverse("apply-letter", args=[letter_token(app)])
    return render(request, "public/status.html", {"form": form, "app": app, "letter_url": letter_url, "pub_nav": "status"}, status=http_status)


def _pdf_response(app):
    try:
        pdf = decision_letter(app)
    except ValueError:
        raise Http404("No decision yet")
    resp = HttpResponse(pdf, content_type="application/pdf")
    resp["Content-Disposition"] = f'inline; filename="CreditWise-decision-{app.reference}.pdf"'
    resp["Cache-Control"] = "private, no-store"
    return resp


@never_cache
def applicant_letter(request, token):
    try:
        data = signing.loads(token, salt=LETTER_SALT, max_age=LETTER_MAX_AGE)
    except signing.BadSignature:
        messages.error(request, "That letter link has expired. Look up your application again to get a new one.")
        return redirect("apply-status")
    return _pdf_response(get_object_or_404(LoanApplication, pk=data["id"]))
