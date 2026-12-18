# CreditWise: intelligent loan approval decision support

CreditWise is a full-stack Django application. It scores loan applications with a scikit-learn model trained on historical
approval decisions, explains each score, and sends every application to a **human loan officer, who makes the final
decision**. It's a portfolio prototype built from the *CreditWise Loan System* problem statement (`docs/problem_statement.pdf`)
and the dataset `data/raw/loan_approval_data.csv`.

> **Responsible-use note.** The model learns *historical approval decisions*. It does **not** predict repayment or default, and it never
> approves or rejects anyone automatically. Scores are labelled as recommendations, explanations describe model behaviour (not causes), and
> fairness results are an audit, not a guarantee.

![Dashboard](docs/screenshots/02_dashboard.png)

## Contents
[Problem](#problem-statement) · [Features](#features) · [Tech stack](#tech-stack) · [Architecture](#architecture) · [Dataset & cleaning](#dataset-and-cleaning) ·
[ML](#machine-learning) · [Explainability & fairness](#explainability-and-fairness) · [Database](#database) · [API](#api) · [Run locally](#run-locally) ·
[Docker](#docker) · [Deployment](#deployment) · [Testing](#testing) · [Screenshots](#screenshots) · [Limitations](#limitations-and-future-work)

## Problem statement
SecureTrust Bank's manual loan verification is slow and inconsistent: good customers get rejected and risky ones approved. The
brief asks for an ML system that analyses applicant details and recommends approval or rejection **before final human verification**.
CreditWise implements that as decision support: fast, consistent and explained recommendations, with an officer recording every outcome.

## Features
* **Secure login** with email and password, plus Admin and Loan Officer roles. Passwords are hashed, failed logins lock out temporarily, cookies are secure, and CSRF protection is on.
* **Loan application form** with every dataset field, client- and server-side validation, and a live affordability snapshot.
* **Real ML predictions**: the trained pipeline is loaded once per process, and every run is stored with its score, threshold, model version and inputs.
* **Explanations**: per-applicant feature contributions with a plain-language summary and a clear non-causal disclaimer.
* **Loan officer review**: a queue of pending applications, decision and notes, agreement with the model tracked, and Admin overrides.
* **Audit trail** of every action (submitted, scored, reviewed, overridden).
* **Dashboard and analytics (Chart.js)**: live figures from the database, model performance, permutation importance, and a fairness audit.
* **REST API** (Django REST Framework) used by the frontend itself, with token auth for other clients.
* **Docker Compose** stack (Gunicorn + PostgreSQL), health checks, and Railway deployment config.

## Tech stack
| Layer | Technology |
|---|---|
| Frontend | Django Templates, HTML, CSS, Bootstrap 5, JavaScript (fetch), Chart.js (all self-hosted) |
| Backend | Python 3.13, Django 6.1, Django REST Framework |
| Database | PostgreSQL with Django ORM and migrations (SQLite only as a local fallback) |
| Machine learning | pandas, NumPy, scikit-learn (matplotlib/Jupyter for offline EDA only) |
| Testing | Django TestCase, DRF APIClient |
| Deployment | Docker, Docker Compose, Gunicorn, WhiteNoise, Railway |

## Architecture
![Architecture](docs/architecture.png)

```
creditwise/          Django settings, URLs, WSGI
apps/accounts/       custom User (email login, roles), login view, lockout, token API, admin, management commands
apps/applications/   LoanApplication model, choices, serializers, REST viewset, workflow services, CSV demo import
apps/predictions/    Prediction model (history)          apps/reviews/   Review model (human decisions)
apps/ml_service/     loads the trained pipeline, predict + explain
apps/analytics/      dashboard statistics and model-metrics API
apps/core/           health check, audit events, error handling, request logging, page views
ml/                  offline pipeline: audit, features, train, evaluate, explain, fairness, predict + artifacts/
templates/ static/   UI (Bootstrap 5 + Chart.js)
notebooks/           EDA notebook       reports/   data quality, cleaning, evaluation, fairness reports + figures
tests/               Django test suite  docker/    entrypoint       docs/   API, DB, ML, deployment, testing docs
```

## Dataset and cleaning
1,000 rows × 20 columns. Every column has 50 missing values (5%). 950 rows are labelled (298 approved, 652 rejected), and **50 have no label and are
excluded from training. They are not treated as rejections.** There are no duplicates. `Applicant_ID` is never used as a feature. The CSV's
categories differ from the PDF (e.g. `Contract`, `Car`, `Semiurban`, `Not Graduate`, `MNC`), and the CSV is treated as the source of truth.
The two employment fields contradict each other in ~170 rows, which is documented. The raw file is never modified: imputation and encoding live inside the model pipeline.

Full details: [data-quality report](reports/data_quality_report.md) · [cleaning decisions](reports/data_cleaning.md) · [EDA notebook](notebooks/01_eda.ipynb) · figures in [`reports/figures`](reports/figures).

## Machine learning
Pipeline: engineered affordability ratios → median / "Missing"-category imputation → scaling and one-hot encoding → classifier →
Platt calibration → F1-optimal threshold. Stratified 60/20/20 split, 5-fold CV grid search on the training split, and no leakage.

| Model (validation) | ROC-AUC | PR-AUC | F1 @ best threshold |
|---|---:|---:|---:|
| Logistic Regression | 0.923 | 0.829 | 0.803 |
| Decision Tree | 0.965 | 0.868 | 0.938 |
| **Random Forest (selected)** | **0.974** | **0.884** | **0.960** |

**Held-out test set (190 rows):** ROC-AUC 0.976 · PR-AUC 0.930 · precision 0.892 · recall 0.967 · F1 0.928 · accuracy 0.953
(always-reject baseline 0.684) · confusion matrix TN 123 / FP 7 / FN 2 / TP 58. Threshold 0.37. Calibration was assessed (test ECE 0.157 → 0.047 after Platt scaling).

Methodology, calibration and limitations: [docs/ML.md](docs/ML.md) · [evaluation report](reports/model_evaluation.md).

## Explainability and fairness
* **Global:** permutation importance. Credit score and DTI ratio dominate, followed by applicant income.
* **Per applicant:** each input is swapped for a typical value and the model re-scored, then the effect is shown as a bar chart and in plain language.
* **Fairness:** out-of-fold group metrics for gender, marital status, age band, area, education and employment. Gender and marital status
  are not model inputs, but an ablation shows that excluding them barely changes the gaps. Age band and employment status fall below the 0.8
  disparate-impact rule of thumb. **No claim is made that the model is unbiased.** See the [fairness report](reports/fairness_report.md).

## Database
PostgreSQL tables: users, loan applications, predictions (history), reviews (human decisions) and audit events. They use foreign keys,
check constraints, indexes and transactional status transitions. See [docs/DATABASE.md](docs/DATABASE.md).

## API
| Method | Endpoint | Purpose |
|---|---|---|
| GET | `/api/health/` | database + model status (public) |
| GET/POST | `/api/applications/` | list (search, filters, paging) / create |
| GET | `/api/applications/{id}/` | detail |
| POST | `/api/applications/{id}/predict/` | run the trained model |
| GET | `/api/applications/{id}/prediction/` · `/predictions/` | latest prediction · history |
| POST | `/api/applications/{id}/review/` | record the final human decision |
| GET | `/api/applications/{id}/reviews/` · `/audit/` | review history · audit trail |
| GET | `/api/dashboard/summary/` | live statistics |
| GET | `/api/model/metrics/` | metrics, comparison, importance, fairness |
| POST | `/api/auth/token/` · GET `/api/auth/me/` | API token · current user |

Full reference with fields, errors and examples: [docs/API.md](docs/API.md).

## Run locally
```bash
git clone https://github.com/prak1804/creditwiseloan.git && cd creditwiseloan
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
export DJANGO_DEBUG=1 DATABASE_URL=postgres://creditwise:<password>@localhost:5432/creditwise   # omit DATABASE_URL to use SQLite
python manage.py migrate && python manage.py createcachetable
DJANGO_ADMIN_EMAIL=admin@example.com DJANGO_ADMIN_PASSWORD='<strong password>' python manage.py ensure_admin
python manage.py import_csv_applications --limit 30 --predict      # optional demo data (labels are not imported)
python manage.py runserver                                          # http://127.0.0.1:8000
```
To retrain everything from the raw CSV: `pip install -r requirements-dev.txt && ./scripts/run_ml_pipeline.sh`.

## Docker
```bash
cp .env.example .env        # set DJANGO_SECRET_KEY, POSTGRES_PASSWORD, DJANGO_ADMIN_EMAIL/PASSWORD
docker compose up --build   # http://localhost:8000
```
The entrypoint waits for PostgreSQL, applies migrations, creates the admin, optionally seeds demo applications (`SEED_DEMO_APPLICATIONS`)
and starts Gunicorn. Data lives in the `pgdata` volume and persists across restarts (verified).

## Deployment
Target: **Railway free plan** (no credit card, includes PostgreSQL), chosen after comparing current free tiers. Config is in `railway.json`.
Step-by-step guide and the platform comparison: [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md).
**Live URL:** not deployed yet. Deployment needs the repository owner's Railway account (see the guide).

## Testing
`python manage.py test tests` runs **48 tests, all passing** on PostgreSQL and SQLite. They cover ML, models and constraints, API validation, auth,
authorization, the workflow, errors and the full login-to-review journey. A browser run of the full journey against the Docker stack passed 32/32 checks with no
console errors. Report: [docs/TESTING.md](docs/TESTING.md).

## Screenshots
| | |
|---|---|
| ![Login](docs/screenshots/01_login.png) Login | ![New application](docs/screenshots/03_new_application.png) Application form |
| ![Result](docs/screenshots/04_prediction_result.png) Model recommendation + explanation | ![Review](docs/screenshots/05_application_detail_review.png) Officer review, history and audit trail |
| ![Applications](docs/screenshots/06_applications.png) Applications table | ![Queue](docs/screenshots/07_review_queue.png) Review queue |
| ![Analytics](docs/screenshots/09_analytics_model.png) Model performance | ![Fairness](docs/screenshots/11_analytics_fairness.png) Fairness audit |

## Limitations and future work
* 950 labelled, apparently synthetic rows: metrics are uncertain and won't transfer to real lending as they stand.
* The label is a past decision, not repayment, so the model can repeat historical bias. Age and employment groups show disparate-impact ratios below 0.8.
* Per-applicant explanations are one-at-a-time substitutions: approximate, and small when a score is far from the threshold.
* Future: retraining from reviewed decisions (with care about feedback loops), monitoring for drift, richer explanations,
  document uploads, email notifications, and fairness constraints evaluated with domain experts.

## Licence and data
Code © the repository owner. The dataset and problem statement are the course materials supplied by the owner. Vendor assets are
Bootstrap (MIT), Bootstrap Icons (MIT), Chart.js (MIT) and Inter (OFL), with licences in `static/vendor/`.
