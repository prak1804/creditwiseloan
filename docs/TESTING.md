# Test report

All results below come from actual runs on 18 Dec 2026. Nothing listed as passed was skipped.

## 1. Automated tests: Django TestCase + DRF APIClient

```bash
python manage.py test tests          # uses DATABASE_URL (PostgreSQL) if set, otherwise SQLite
```

| Run | Database | Result |
|---|---|---|
| Local | PostgreSQL 16 | **48 tests, OK** (22.4 s) |
| Local | SQLite fallback | **48 tests, OK** |

Tests run with production-like settings (DEBUG off), except that the HTTPS redirect is disabled for the plain-HTTP test client.

| File | Tests | What is covered |
|---|---:|---|
| `tests/test_ml.py` | 11 | raw CSV shape; unlabelled rows excluded (not treated as rejections); category normalisation; feature engineering with missing/zero values; pipeline fit; ID and sensitive features not used; model + metadata load and agree; strong vs weak profile ordering; missing inputs; unknown category / non-numeric input; explanation consistent with the model; gender does not change the score |
| `tests/test_models.py` | 7 | password hashing; unique normalised email; reference generation; DB check constraints (credit score, DTI, age, amount); prediction constraints and relations; exact model feature mapping; form choices match the model schema |
| `tests/test_api.py` | 21 | public health; auth required on every endpoint; inactive users; token auth; CSRF enforced for session clients; create; missing fields; 10 invalid-value cases; read-only fields; list search/filters/404 envelope; prediction equals the trained pipeline's output; strong/weak profiles; prediction history; model unavailable → 503 with nothing saved; review before prediction → 409; review validation; officer review then lock (403); admin override with audit trail; dashboard counts follow DB changes; model metrics; API root |
| `tests/test_pages.py` | 8 | pages require login; login failure/success; all pages render; open-redirect blocked; login lockout after 5 failures (429); logout is POST-only; admin site restricted to Admin role; custom 404; security headers |
| `tests/test_integration.py` | 1 | full journey through HTTP with session + CSRF: login → submit → predict → result page → review queue → officer decision → dashboard → audit trail |

## 2. Browser end-to-end checks (Chrome, Playwright, development tooling only)

To check the real UI, a Playwright script drove Chrome through the whole journey. The script was used during development and is not in the
repository, to keep the project stack small. Run against **the Docker Compose stack (Gunicorn + PostgreSQL, DEBUG off)**: **32/32 checks passed.**

Checked: redirect to login; login client-side validation; wrong-password message; login with `?next=`; dashboard KPIs from the API;
sidebar navigation (4 pages); empty-form validation (≥15 fields flagged); out-of-range credit score blocked; live affordability
snapshot; submit → real prediction → result page; recommendation, contributions and "not a final decision" label shown; review requires
decision + notes; review saved and shown; audit trail with 3 events; officer cannot review twice; dashboard total +1; search; empty state;
analytics charts (≥8 canvases); fairness table; mobile (390 px): no horizontal overflow on the dashboard or form, menu button shown;
logout; pages protected after logout; **no browser console errors; no failed requests or 5xx responses.**

Bugs found and fixed through these runs: URL-name collision between API and page routes (sidebar linked to the JSON API);
charts in hidden analytics tabs rendering at zero size; review-form errors not clearing; Swagger assets from a blocked CDN (later
removed with the simplified stack); avatar initials; source-map references breaking `collectstatic` in Docker; seed command not idempotent.

## 3. Docker verification

| Check | Result |
|---|---|
| `docker compose up` builds and starts `db` (PostgreSQL 17) and `web` (Gunicorn) | ✅ both healthy |
| Django connects to PostgreSQL, migrations run | ✅ `database ready (postgresql)`, all migrations applied |
| Model loads | ✅ `/api/health/` → `{"status":"ok","database":{"vendor":"postgresql"},"model":{"loaded":true,"version":"1.0.0"}}` |
| Predictions work | ✅ 30 seeded applications scored, browser journey passes |
| Data persists across `docker compose down` / `up` | ✅ 61 applications, 61 predictions, 1 review, 2 users before and after |
| Seeding is idempotent | ✅ restart imports 0 additional rows |

## 4. Not yet tested

* Public deployment: blocked on a Railway account (see `docs/DEPLOYMENT.md`). No public URL has been tested.
* Load/performance testing and cross-browser testing beyond Chrome.
