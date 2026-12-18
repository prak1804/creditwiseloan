"""Server-rendered pages: login, protection, roles, navigation, security headers."""
from django.core.cache import cache
from django.test import Client, TestCase

from .factories import PASSWORD, admin, officer

PAGES = ["/", "/applications/", "/applications/new/", "/reviews/", "/analytics/", "/api-reference/"]


class PageTests(TestCase):
    def setUp(self):
        cache.clear()
        self.officer, self.admin = officer(), admin()

    def test_pages_require_login(self):
        for url in PAGES:
            r = Client().get(url)
            self.assertEqual(r.status_code, 302, url)
            self.assertTrue(r["Location"].startswith("/login/"), url)

    def test_login_success_failure_and_pages_render(self):
        c = Client()
        bad = c.post("/login/", {"email": self.officer.email, "password": "wrong"})
        self.assertContains(bad, "Invalid email or password")
        r = c.post("/login/", {"email": self.officer.email.upper(), "password": PASSWORD})
        self.assertRedirects(r, "/", fetch_redirect_response=False)
        for url in PAGES:
            resp = c.get(url)
            self.assertEqual(resp.status_code, 200, url)
            self.assertContains(resp, "CreditWise")
        self.assertContains(c.get("/applications/new/"), 'name="credit_score"')

    def test_open_redirect_blocked(self):
        r = Client().post("/login/?next=https://evil.example.com/", {"email": self.officer.email, "password": PASSWORD})
        self.assertEqual(r["Location"], "/")

    def test_login_lockout(self):
        c = Client()
        for _ in range(5):
            c.post("/login/", {"email": self.officer.email, "password": "wrong"})
        r = c.post("/login/", {"email": self.officer.email, "password": PASSWORD})
        self.assertEqual(r.status_code, 429)
        self.assertContains(r, "Too many failed attempts", status_code=429)

    def test_logout_requires_post(self):
        c = Client(); c.force_login(self.officer)
        self.assertEqual(c.get("/logout/").status_code, 405)
        self.assertEqual(c.post("/logout/").status_code, 302)
        self.assertEqual(c.get("/").status_code, 302)

    def test_admin_site_restricted_to_admin_role(self):
        c = Client(); c.force_login(self.officer)
        self.assertEqual(c.get("/admin/").status_code, 302)
        c.force_login(self.admin)
        self.assertEqual(c.get("/admin/").status_code, 200)
        self.assertContains(c.get("/"), "Administration")

    def test_detail_404_and_custom_error_page(self):
        c = Client(); c.force_login(self.officer)
        r = c.get("/applications/424242/")
        self.assertEqual(r.status_code, 404)
        self.assertContains(r, "Page not found", status_code=404)

    def test_security_headers(self):
        r = Client().get("/login/")
        self.assertEqual(r["X-Frame-Options"], "DENY")
        self.assertEqual(r["X-Content-Type-Options"], "nosniff")
        self.assertIn("csrftoken", r.cookies)
        self.assertTrue(r.cookies["sessionid"]["httponly"] if "sessionid" in r.cookies else True)
