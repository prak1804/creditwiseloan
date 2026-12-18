"""End-to-end browser test of the full user journey (Playwright + Chrome/Chromium).

    python tests/e2e/browser_e2e.py --base http://127.0.0.1:8000 --email officer@... --password ... [--screenshots docs/screenshots]

Checks: login validation + error, navigation, form validation, submission → real prediction → result page,
human review, dashboard/analytics rendering, console errors, failed network requests, mobile layout.
Exits non-zero on any failure. Prints a JSON report.
"""
import argparse
import json
import os
import sys
import time
from urllib.parse import urlparse

from playwright.sync_api import sync_playwright

p = argparse.ArgumentParser()
p.add_argument("--base", default="http://127.0.0.1:8000")
p.add_argument("--email", required=True)
p.add_argument("--password", required=True)
p.add_argument("--screenshots", default="")
p.add_argument("--chrome", default=os.environ.get("CHROME_PATH", "/usr/bin/google-chrome"))
a = p.parse_args()

results, console_errors, failed_requests = [], [], []


def check(name, cond, detail=""):
    results.append({"check": name, "passed": bool(cond), "detail": detail})
    print(("PASS " if cond else "FAIL ") + name + (f" — {detail}" if detail and not cond else ""))


def shot(page, name, full=True):
    if a.screenshots:
        page.wait_for_timeout(1800)  # let Chart.js animations finish
        os.makedirs(a.screenshots, exist_ok=True)
        page.screenshot(path=os.path.join(a.screenshots, name + ".png"), full_page=full)


with sync_playwright() as pw:
    browser = pw.chromium.launch(executable_path=a.chrome if os.path.exists(a.chrome) else None, args=["--no-sandbox"])
    ctx = browser.new_context(viewport={"width": 1440, "height": 900}, device_scale_factor=1)
    page = ctx.new_page()
    page.on("console", lambda m: console_errors.append(f"{page.url}: {m.text}") if m.type == "error" else None)
    page.on("requestfailed", lambda r: failed_requests.append(f"{r.method} {r.url} {r.failure}") if "ERR_ABORTED" not in (r.failure or "") else None)
    page.on("response", lambda r: failed_requests.append(f"{r.status} {r.url}") if r.status >= 500 else None)

    # protected page redirects to login
    page.goto(a.base + "/analytics/")
    check("unauthenticated user redirected to login", "/login/" in page.url, page.url)
    shot(page, "01_login", full=False)

    # client-side validation
    page.click("#login-btn")
    check("login client validation flags empty fields", page.locator("#id_email.is-invalid").count() == 1)
    # wrong password
    page.fill("#id_email", a.email); page.fill("#id_password", "wrong-password-123"); page.click("#login-btn")
    page.wait_for_load_state()
    check("wrong password shows error", page.locator(".alert-danger").count() == 1 and "Invalid email or password" in page.content())
    page.fill("#id_email", a.email); page.fill("#id_password", a.password); page.click("#login-btn")
    page.wait_for_url("**/analytics/")
    check("login succeeds and honours ?next= redirect", page.url.endswith("/analytics/"), page.url)
    page.goto(a.base + "/")
    page.wait_for_selector("#kpis .cw-kpi-value"); page.wait_for_timeout(700)
    check("dashboard KPIs rendered from API", page.locator("#kpis .cw-kpi").count() == 5)
    before_total = int(page.locator("#kpis .cw-kpi-value").first.inner_text().replace(",", ""))

    # navigation
    for label, path in [("Applications", "/applications/"), ("Review queue", "/reviews/"), ("Analytics", "/analytics/"), ("New application", "/applications/new/")]:
        page.click(f".cw-nav a[href='{path}']"); page.wait_for_load_state()
        check(f"nav → {label}", urlparse(page.url).path == path, page.url)

    # form validation
    page.click("#submit-btn")
    n_invalid = page.locator("#app-form .is-invalid").count()
    check("empty form shows field errors", n_invalid >= 15, f"{n_invalid} invalid")
    page.fill("#f-credit_score", "1200")
    page.click("#fill-example")
    RUN_NAME = f"E2E Applicant {int(time.time())}"
    page.fill("#f-applicant_name", RUN_NAME)
    page.fill("#f-credit_score", "1200")
    page.click("#submit-btn")
    check("out-of-range credit score blocked client-side", page.locator("#f-credit_score.is-invalid").count() == 1)
    page.fill("#f-credit_score", "745")
    check("affordability snapshot computed", page.locator("#s-lti").inner_text() != "—")
    shot(page, "03_new_application")
    page.click("#submit-btn")
    page.wait_for_url("**/result/", timeout=20000)
    page.wait_for_selector(".cw-result")
    check("submission → prediction → result page", "/result/" in page.url)
    verdict = page.locator(".cw-result .verdict").inner_text()
    check("result shows recommendation", verdict in ("Recommend approval", "Recommend rejection"), verdict)
    check("result shows SHAP contributions", page.locator(".cw-contrib").count() >= 5)
    check("result labelled as recommendation, not decision", "not a final decision" in page.content())
    shot(page, "04_prediction_result")
    app_url = page.url.replace("result/", "")

    # review
    page.goto(app_url); page.wait_for_selector("#review-form")
    page.click("#review-btn")
    check("review requires decision + notes", page.locator("#notes.is-invalid").count() == 1)
    page.click("label[for=d-approve]" if verdict == "Recommend approval" else "label[for=d-reject]")
    page.fill("#notes", "Verified salary slips and bank statements. Agree with the model recommendation.")
    shot(page, "05_application_detail_review")
    page.click("#review-btn")
    page.wait_for_selector("#review-history .border")
    check("review saved and shown in history", "Agrees with model" in page.inner_text("#review-history"))
    check("audit trail shows 3 events", page.locator("#audit li").count() == 3)
    check("officer cannot review again", "Only an Admin can override" in page.inner_text("#review-body"))

    # dashboard updated
    page.goto(a.base + "/"); page.wait_for_selector("#kpis .cw-kpi-value"); page.wait_for_timeout(900)
    after_total = int(page.locator("#kpis .cw-kpi-value").first.inner_text().replace(",", ""))
    check("dashboard total increased by 1", after_total == before_total + 1, f"{before_total}→{after_total}")
    shot(page, "02_dashboard")

    # applications list search + filter
    page.goto(a.base + "/applications/"); page.wait_for_selector("#table table")
    shot(page, "06_applications")
    page.fill("input[name=search]", RUN_NAME); page.wait_for_timeout(900)
    check("search filters list", page.locator("#table tbody tr").count() == 1)
    page.fill("input[name=search]", "zzzz-no-match"); page.wait_for_timeout(900)
    check("empty state on no match", page.locator("#table .cw-empty").count() == 1)

    page.goto(a.base + "/reviews/"); page.wait_for_selector("#queue table, #queue .cw-empty"); shot(page, "07_review_queue")

    page.goto(a.base + "/analytics/"); page.wait_for_timeout(1500)
    check("analytics charts rendered", page.locator("canvas").count() >= 8)
    shot(page, "08_analytics_applications")
    for tab, name in [("Model performance", "09_analytics_model"), ("Feature importance", "10_analytics_importance"), ("Fairness", "11_analytics_fairness")]:
        page.click(f"button.nav-link:has-text('{tab}')"); page.wait_for_timeout(700); shot(page, name)
    check("fairness table rendered", page.locator("#fair-summary tbody tr").count() >= 5)

    page.goto(a.base + "/api/docs/"); page.wait_for_timeout(2500); shot(page, "12_swagger", full=False)

    # mobile
    m = browser.new_context(viewport={"width": 390, "height": 844}, storage_state=ctx.storage_state())
    mp = m.new_page()
    mp.on("console", lambda msg: console_errors.append(f"mobile {mp.url}: {msg.text}") if msg.type == "error" else None)
    mp.goto(a.base + "/"); mp.wait_for_selector("#kpis .cw-kpi-value"); mp.wait_for_timeout(600)
    overflow = mp.evaluate("document.documentElement.scrollWidth - window.innerWidth")
    check("mobile: no horizontal overflow on dashboard", overflow <= 1, f"overflow {overflow}px")
    check("mobile: sidebar hidden behind menu button", mp.locator(".cw-menu-btn").is_visible())
    shot(mp, "13_mobile_dashboard", full=False)
    mp.goto(a.base + "/applications/new/"); mp.wait_for_timeout(500)
    check("mobile: form usable without overflow", mp.evaluate("document.documentElement.scrollWidth - window.innerWidth") <= 1)

    # logout
    page.goto(a.base + "/"); page.click(".cw-avatar"); page.click("button:has-text('Sign out')"); page.wait_for_url("**/login/")
    check("logout returns to login", "/login/" in page.url)
    page.goto(a.base + "/"); check("after logout, pages are protected", "/login/" in page.url)
    browser.close()

swagger_noise = [e for e in console_errors if "/api/docs/" not in e]
check("no browser console errors", not swagger_noise, "; ".join(swagger_noise[:5]))
check("no failed network requests / 5xx", not failed_requests, "; ".join(failed_requests[:5]))
report = {"passed": sum(r["passed"] for r in results), "failed": sum(not r["passed"] for r in results), "results": results,
          "console_errors": console_errors, "failed_requests": failed_requests, "base": a.base, "at": time.strftime("%Y-%m-%d %H:%M:%S")}
print(json.dumps({k: report[k] for k in ("passed", "failed")}))
if os.environ.get("E2E_REPORT"):
    with open(os.environ["E2E_REPORT"], "w") as fh:
        json.dump(report, fh, indent=2)
sys.exit(1 if report["failed"] else 0)
