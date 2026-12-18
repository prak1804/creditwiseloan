"""Complete journey through the real HTTP stack with session auth + CSRF, as the browser does it:
login → submit → predict → view explanation → officer review → dashboard → audit history."""
from django.test import TestCase
from rest_framework.test import APIClient

from .factories import PASSWORD, VALID, officer


class FullJourneyTest(TestCase):
    def test_login_to_final_review(self):
        user = officer()
        c = APIClient(enforce_csrf_checks=True)
        page = c.get("/login/")
        token = page.cookies["csrftoken"].value
        r = c.post("/login/", {"email": user.email, "password": PASSWORD, "csrfmiddlewaretoken": token})
        self.assertEqual(r.status_code, 302)
        self.assertEqual(c.get("/").status_code, 200)
        csrf = c.cookies["csrftoken"].value
        h = {"HTTP_X_CSRFTOKEN": csrf}

        app = c.post("/api/applications/", VALID, format="json", **h)
        self.assertEqual(app.status_code, 201, app.content)
        aid = app.json()["id"]
        pred = c.post(f"/api/applications/{aid}/predict/", format="json", **h)
        self.assertEqual(pred.status_code, 201)
        self.assertEqual(c.get(f"/applications/{aid}/result/").status_code, 200)
        self.assertEqual(c.get(f"/api/applications/{aid}/prediction/").json()["id"], pred.json()["id"])

        queue = c.get("/api/applications/?status=PENDING_REVIEW").json()
        self.assertEqual([x["id"] for x in queue["results"]], [aid])

        decision = "APPROVED" if pred.json()["recommendation"] == "APPROVE" else "REJECTED"
        rv = c.post(f"/api/applications/{aid}/review/", {"decision": decision, "notes": "All documents verified in branch."}, format="json", **h)
        self.assertEqual(rv.status_code, 201)
        self.assertTrue(rv.json()["agrees_with_model"])

        t = c.get("/api/dashboard/summary/").json()["totals"]
        self.assertEqual((t["applications"], t["pending_review"], t["reviews_recorded"]), (1, 0, 1))
        self.assertEqual(t["human_model_agreement_rate"], 1.0)
        self.assertEqual(len(c.get(f"/api/applications/{aid}/audit/").json()), 3)
        self.assertEqual(c.get("/api/applications/?status=PENDING_REVIEW").json()["count"], 0)
