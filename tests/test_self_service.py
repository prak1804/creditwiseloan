"""Applicant self-service: public form, automatic scoring, status lookup, decision letters and emails."""
import re
import zlib

from django.core import mail, signing
from django.test import TestCase
from rest_framework.test import APIClient

from apps.applications.models import LoanApplication
from apps.applications.public_views import LETTER_SALT
from apps.applications.services import record_review
from apps.core.models import AuditEvent
from apps.letters.pdf import Page
from apps.notifications.models import Notification

from .factories import VALID, officer

FORM = {**VALID, "applicant_email": "Priya@Example.com", "consent": "on"}


class ApplyFormTests(TestCase):
    def submit(self, data=FORM):
        return self.client.post("/apply/", data)

    def test_form_is_public(self):
        r = self.client.get("/apply/")
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, "Apply for a loan")

    def test_valid_submission_is_scored_queued_and_confirmed(self):
        r = self.submit()
        self.assertRedirects(r, "/apply/submitted/", fetch_redirect_response=False)
        app = LoanApplication.objects.get()
        self.assertEqual(app.source, LoanApplication.Source.SELF_SERVICE)
        self.assertIsNone(app.created_by)
        self.assertEqual(app.applicant_email, "priya@example.com")
        self.assertEqual(app.status, LoanApplication.Status.PENDING_REVIEW)  # scored automatically, awaiting an officer
        self.assertEqual(app.predictions.count(), 1)
        self.assertIsNone(app.predictions.get().created_by)
        note = Notification.objects.get()
        self.assertEqual((note.kind, note.recipient), (Notification.Kind.RECEIVED, "priya@example.com"))
        self.assertEqual(len(mail.outbox), 1)
        self.assertIn(app.reference, mail.outbox[0].subject)
        self.assertIn("/apply/status/", mail.outbox[0].body)
        done = self.client.get("/apply/submitted/")
        self.assertContains(done, app.reference)
        self.assertNotContains(done, "Recommend")  # the applicant never sees the model output

    def test_invalid_submission_shows_errors_and_saves_nothing(self):
        r = self.submit({**FORM, "credit_score": 1200, "applicant_email": "nope"})
        self.assertEqual(r.status_code, 400)
        self.assertIn("credit_score", r.context["form"].errors)
        self.assertIn("applicant_email", r.context["form"].errors)
        self.assertEqual(LoanApplication.objects.count(), 0)

    def test_consent_and_employment_consistency_are_required(self):
        data = {**FORM, "employment_status": "Unemployed", "employer_category": "Private"}
        data.pop("consent")
        errors = self.submit(data).context["form"].errors
        self.assertIn("consent", errors)
        self.assertIn("employer_category", errors)

    def test_honeypot_submission_is_dropped(self):
        self.assertRedirects(self.submit({**FORM, "website": "http://spam"}), "/apply/submitted/", target_status_code=302)
        self.assertEqual(LoanApplication.objects.count(), 0)

    def test_submissions_are_rate_limited(self):
        for _ in range(5):
            self.submit()
        r = self.submit()
        self.assertEqual(r.status_code, 429)
        self.assertEqual(LoanApplication.objects.count(), 5)


class StatusAndLetterTests(TestCase):
    def setUp(self):
        self.client.post("/apply/", FORM)
        self.app = LoanApplication.objects.get()
        self.officer = officer()

    def lookup(self, ref=None, email="priya@example.com"):
        return self.client.post("/apply/status/", {"reference": ref or self.app.reference.lower(), "email": email})

    def decide(self, decision="APPROVED"):
        with self.captureOnCommitCallbacks(execute=True):
            record_review(self.app, self.officer, decision, "Strong credit history and affordable repayments.")
        self.app.refresh_from_db()

    def test_lookup_requires_matching_email(self):
        r = self.lookup(email="someone@else.com")
        self.assertEqual(r.status_code, 404)
        self.assertContains(r, "find an application with that reference", status_code=404)
        self.assertNotContains(r, self.app.applicant_name, status_code=404)

    def test_lookup_shows_progress_without_model_output(self):
        r = self.lookup()
        self.assertContains(r, "Under review")
        self.assertNotContains(r, "Download decision letter")
        self.assertNotContains(r, "Recommend")
        self.assertNotContains(r, "score")

    def test_decision_emails_applicant_and_offers_letter(self):
        self.decide("REJECTED")
        note = Notification.objects.filter(kind=Notification.Kind.DECISION).get()
        self.assertIn("not approved", note.body)
        self.assertTrue(AuditEvent.objects.filter(application=self.app, action=AuditEvent.Action.NOTIFIED).exists())
        r = self.lookup()
        self.assertContains(r, "Not approved this time")
        url = re.search(r'href="(/apply/letter/[^"]+)"', r.content.decode()).group(1)
        pdf = self.client.get(url)
        self.assertEqual(pdf["Content-Type"], "application/pdf")
        self.assertTrue(pdf.content.startswith(b"%PDF-1.4"))
        stream = zlib.decompress(re.search(rb"stream\n(.*)\nendstream", pdf.content, re.S).group(1)).decode("cp1252")
        self.assertIn("Application not approved", stream)
        self.assertIn(self.app.reference, stream)
        self.assertNotIn("score", stream.lower())

    def test_tampered_letter_token_is_rejected(self):
        self.decide()
        token = signing.dumps({"id": self.app.pk}, salt="wrong-salt")
        self.assertRedirects(self.client.get(f"/apply/letter/{token}/"), "/apply/status/")
        good = signing.dumps({"id": self.app.pk}, salt=LETTER_SALT)
        self.assertEqual(self.client.get(f"/apply/letter/{good}/").status_code, 200)

    def test_staff_letter_needs_login_and_a_decision(self):
        url = f"/applications/{self.app.pk}/letter.pdf"
        self.assertEqual(self.client.get(url).status_code, 302)
        self.client.force_login(self.officer)
        self.assertEqual(self.client.get(url).status_code, 404)
        self.decide()
        r = self.client.get(url)
        self.assertEqual(r.status_code, 200)
        self.assertIn(b"%%EOF", r.content)

    def test_api_exposes_source_notifications_and_letter(self):
        c = APIClient()
        c.force_authenticate(self.officer)
        data = c.get(f"/api/applications/{self.app.pk}/").json()
        self.assertEqual(data["source"], "SELF_SERVICE")
        self.assertEqual(data["created_by"], "the applicant (self-service)")
        self.assertIsNone(data["letter_url"])
        audit = c.get(f"/api/applications/{self.app.pk}/audit/").json()
        self.assertEqual({a["actor"] for a in audit}, {"Applicant", "System"})
        self.decide()
        self.assertTrue(c.get(f"/api/applications/{self.app.pk}/").json()["letter_url"].endswith("letter.pdf"))
        kinds = [n["kind"] for n in c.get(f"/api/applications/{self.app.pk}/notifications/").json()]
        self.assertEqual(sorted(kinds), ["DECISION", "RECEIVED"])


class PdfWriterTests(TestCase):
    def test_xref_offsets_point_at_objects(self):
        p = Page()
        p.text(50, 50, "Hello (world) \\ ₹ – ok")
        pdf = p.render("t")
        xref = int(re.search(rb"startxref\n(\d+)", pdf).group(1))
        self.assertTrue(pdf[xref:].startswith(b"xref"))
        offsets = [int(o) for o in re.findall(rb"(\d{10}) 00000 n", pdf)]
        for i, off in enumerate(offsets, 1):
            self.assertTrue(pdf[off:].startswith(b"%d 0 obj" % i))
