"""REST API: validation, persistence, authentication, authorization, workflow, error handling."""
from unittest import mock

from django.test import TestCase, override_settings
from rest_framework.test import APIClient

from apps.applications.models import LoanApplication
from apps.core.models import AuditEvent
from apps.ml_service import service as ml
from apps.predictions.models import Prediction
from ml.predict import load_model

from .factories import PASSWORD, VALID, WEAK, admin, officer


class APITestBase(TestCase):
    def setUp(self):
        self.officer, self.admin = officer(), admin()
        self.c = APIClient()
        self.c.force_authenticate(self.officer)

    def create(self, data=VALID, client=None):
        r = (client or self.c).post("/api/applications/", data, format="json")
        self.assertEqual(r.status_code, 201, r.content)
        return r.json()


class HealthAndAuthTests(APITestBase):
    def test_health_is_public(self):
        r = APIClient().get("/api/health/")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json()["status"], "ok")
        self.assertTrue(r.json()["model"]["loaded"])

    def test_endpoints_require_authentication(self):
        anon = APIClient()
        for method, url in [("get", "/api/applications/"), ("post", "/api/applications/"), ("get", "/api/dashboard/summary/"),
                            ("get", "/api/model/metrics/"), ("post", "/api/applications/1/predict/")]:
            with self.subTest(url=url):
                r = getattr(anon, method)(url, {}, format="json")
                self.assertIn(r.status_code, (401, 403))
                self.assertIn("error", r.json())

    def test_inactive_user_rejected(self):
        self.officer.is_active = False; self.officer.save()
        c = APIClient(); c.force_authenticate(self.officer)
        self.assertEqual(c.get("/api/applications/").status_code, 403)

    def test_token_auth(self):
        c = APIClient()
        bad = c.post("/api/auth/token/", {"email": self.officer.email, "password": "nope"}, format="json")
        self.assertEqual(bad.status_code, 400)
        r = c.post("/api/auth/token/", {"email": self.officer.email, "password": PASSWORD}, format="json")
        self.assertEqual(r.status_code, 200)
        c.credentials(HTTP_AUTHORIZATION="Token " + r.json()["token"])
        me = c.get("/api/auth/me/").json()
        self.assertEqual(me["role"], "OFFICER")

    def test_session_csrf_enforced(self):
        c = APIClient(enforce_csrf_checks=True)
        c.login(email=self.officer.email, password=PASSWORD)
        r = c.post("/api/applications/", VALID, format="json")
        self.assertEqual(r.status_code, 403)
        self.assertIn("CSRF", r.json()["error"]["message"])


class ApplicationValidationTests(APITestBase):
    def test_create_valid(self):
        d = self.create()
        self.assertTrue(d["reference"].startswith("CW-"))
        self.assertEqual(d["status"], "SUBMITTED")
        self.assertIsNone(d["latest_prediction"])
        app = LoanApplication.objects.get(pk=d["id"])
        self.assertEqual(app.created_by, self.officer)
        self.assertEqual(AuditEvent.objects.filter(application=app, action="CREATED").count(), 1)

    def test_missing_required_fields(self):
        r = self.c.post("/api/applications/", {"applicant_name": "X Y"}, format="json")
        self.assertEqual(r.status_code, 400)
        details = r.json()["error"]["details"]
        for f in ["credit_score", "dti_ratio", "loan_amount", "loan_purpose", "gender"]:
            self.assertIn(f, details)

    def test_invalid_values(self):
        cases = {"credit_score": 1000, "dti_ratio": 1.4, "age": 15, "loan_amount": 0, "loan_term": 30, "loan_purpose": "Yacht",
                 "employment_status": "Astronaut", "applicant_income": -5, "applicant_email": "not-an-email", "applicant_name": " "}
        for field, bad in cases.items():
            with self.subTest(field=field):
                r = self.c.post("/api/applications/", {**VALID, field: bad}, format="json")
                self.assertEqual(r.status_code, 400, field)
                self.assertIn(field, r.json()["error"]["details"])
        self.assertEqual(LoanApplication.objects.count(), 0)

    def test_read_only_fields_ignored(self):
        d = self.create({**VALID, "status": "APPROVED", "reference": "HACK"})
        self.assertEqual(d["status"], "SUBMITTED")
        self.assertNotEqual(d["reference"], "HACK")

    def test_list_search_filter_and_404(self):
        a = self.create(); b = self.create(WEAK)
        self.c.post(f"/api/applications/{a['id']}/predict/")
        self.assertEqual(self.c.get("/api/applications/").json()["count"], 2)
        self.assertEqual(self.c.get("/api/applications/?search=Arjun").json()["count"], 1)
        self.assertEqual(self.c.get("/api/applications/?status=PENDING_REVIEW").json()["results"][0]["id"], a["id"])
        self.assertEqual(self.c.get("/api/applications/?status=SUBMITTED").json()["results"][0]["id"], b["id"])
        self.assertEqual(self.c.get("/api/applications/?recommendation=APPROVE").json()["count"], 1)
        self.assertEqual(self.c.get(f"/api/applications/{a['id']}/").status_code, 200)
        r = self.c.get("/api/applications/99999/")
        self.assertEqual(r.status_code, 404)
        self.assertEqual(r.json()["error"]["code"], "not_found")


class PredictionTests(APITestBase):
    def test_prediction_uses_trained_pipeline(self):
        d = self.create()
        self.assertEqual(self.c.get(f"/api/applications/{d['id']}/prediction/").status_code, 404)
        r = self.c.post(f"/api/applications/{d['id']}/predict/")
        self.assertEqual(r.status_code, 201)
        p = r.json()
        app = LoanApplication.objects.get(pk=d["id"])
        expected = float(load_model().predict_proba(app.to_model_input())[0])
        self.assertAlmostEqual(p["score"], expected, places=6)
        self.assertEqual(p["recommendation"], "APPROVE" if expected >= p["threshold"] else "REJECT")
        self.assertEqual(p["model_version"], load_model().version)
        self.assertTrue(p["explanation"]["contributions"])
        self.assertIn("disclaimer", p["explanation"])
        self.assertEqual(app.status, "PENDING_REVIEW")
        self.assertEqual(self.c.get(f"/api/applications/{d['id']}/prediction/").json()["id"], p["id"])

    def test_strong_and_weak_profiles(self):
        good = self.c.post(f"/api/applications/{self.create()['id']}/predict/").json()
        weak = self.c.post(f"/api/applications/{self.create(WEAK)['id']}/predict/").json()
        self.assertEqual(good["recommendation"], "APPROVE")
        self.assertEqual(weak["recommendation"], "REJECT")
        self.assertGreater(good["score"], weak["score"])

    def test_prediction_history_kept(self):
        d = self.create()
        self.c.post(f"/api/applications/{d['id']}/predict/"); self.c.post(f"/api/applications/{d['id']}/predict/")
        self.assertEqual(len(self.c.get(f"/api/applications/{d['id']}/predictions/").json()), 2)
        self.assertEqual(Prediction.objects.filter(application_id=d["id"]).count(), 2)

    def test_model_unavailable_returns_503_and_saves_nothing(self):
        d = self.create()
        with mock.patch.object(ml, "_model", None), override_settings(ML_MODEL_PATH="/nonexistent/model.joblib"):
            r = self.c.post(f"/api/applications/{d['id']}/predict/")
            self.assertEqual(r.status_code, 503)
            self.assertEqual(r.json()["error"]["code"], "model_unavailable")
            self.assertEqual(APIClient().get("/api/health/").status_code, 503)
        self.assertEqual(Prediction.objects.count(), 0)
        self.assertEqual(LoanApplication.objects.get(pk=d["id"]).status, "SUBMITTED")


class ReviewTests(APITestBase):
    def predicted(self, data=VALID):
        d = self.create(data)
        p = self.c.post(f"/api/applications/{d['id']}/predict/").json()
        return d["id"], p

    def test_review_requires_prediction(self):
        d = self.create()
        r = self.c.post(f"/api/applications/{d['id']}/review/", {"decision": "APPROVED", "notes": "Documents verified ok"}, format="json")
        self.assertEqual(r.status_code, 409)

    def test_review_validation(self):
        aid, _ = self.predicted()
        r = self.c.post(f"/api/applications/{aid}/review/", {"decision": "MAYBE", "notes": "short"}, format="json")
        self.assertEqual(r.status_code, 400)
        self.assertIn("decision", r.json()["error"]["details"]); self.assertIn("notes", r.json()["error"]["details"])

    def test_officer_review_and_lock(self):
        aid, p = self.predicted()
        r = self.c.post(f"/api/applications/{aid}/review/", {"decision": "REJECTED", "notes": "Income documents could not be verified."}, format="json")
        self.assertEqual(r.status_code, 201)
        rv = r.json()
        self.assertEqual(rv["prediction"], p["id"])
        self.assertEqual(rv["agrees_with_model"], p["recommendation"] == "REJECT")
        self.assertEqual(LoanApplication.objects.get(pk=aid).status, "REJECTED")
        again = self.c.post(f"/api/applications/{aid}/review/", {"decision": "APPROVED", "notes": "Changed my mind about it"}, format="json")
        self.assertEqual(again.status_code, 403)

    def test_admin_override(self):
        aid, _ = self.predicted()
        self.c.post(f"/api/applications/{aid}/review/", {"decision": "REJECTED", "notes": "Initial officer decision."}, format="json")
        ac = APIClient(); ac.force_authenticate(self.admin)
        r = ac.post(f"/api/applications/{aid}/review/", {"decision": "APPROVED", "notes": "Override after appeal with new documents."}, format="json")
        self.assertEqual(r.status_code, 201)
        self.assertTrue(r.json()["is_override"])
        self.assertEqual(LoanApplication.objects.get(pk=aid).status, "APPROVED")
        actions = [e["action"] for e in self.c.get(f"/api/applications/{aid}/audit/").json()]
        self.assertEqual(actions, ["OVERRIDDEN", "REVIEWED", "PREDICTED", "CREATED"])
        self.assertEqual(len(self.c.get(f"/api/applications/{aid}/reviews/").json()), 2)


class AnalyticsTests(APITestBase):
    def test_dashboard_counts_reflect_database(self):
        s = self.c.get("/api/dashboard/summary/").json()
        self.assertEqual(s["totals"]["applications"], 0)
        a = self.create(); self.create(WEAK)
        self.c.post(f"/api/applications/{a['id']}/predict/")
        self.c.post(f"/api/applications/{a['id']}/review/", {"decision": "APPROVED", "notes": "Verified documents fully."}, format="json")
        t = self.c.get("/api/dashboard/summary/").json()["totals"]
        self.assertEqual(t["applications"], 2)
        self.assertEqual(t["model_approve"] + t["model_reject"], 1)
        self.assertEqual(t["awaiting_prediction"], 1)
        self.assertEqual(t["human_approved"], 1)
        self.assertEqual(t["reviews_recorded"], 1)

    def test_model_metrics(self):
        m = self.c.get("/api/model/metrics/").json()
        for k in ["model", "metrics", "model_comparison", "global_importance", "fairness", "calibration", "threshold_table"]:
            self.assertIn(k, m)
        self.assertIn("NOT repayment", m["target_definition"])

    def test_browsable_api_root_lists_applications(self):
        r = self.c.get("/api/", HTTP_ACCEPT="application/json")
        self.assertEqual(r.status_code, 200)
        self.assertIn("applications", r.json())
