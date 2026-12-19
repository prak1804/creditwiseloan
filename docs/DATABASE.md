# Database

PostgreSQL is the primary database (tested with PostgreSQL 16 locally and 17 in Docker). SQLite is used only
when `DATABASE_URL` is unset, as a local-development fallback. All schema changes go through Django migrations.

## Schema

```
accounts_user ─┬─< applications_loanapplication ─┬─< predictions_prediction ─┐
               │                                  ├─< reviews_review >─────────┘ (review → prediction it was based on)
               ├─< predictions_prediction         └─< core_auditevent
               ├─< reviews_review (reviewer)
               └─< core_auditevent (actor)
```

| Table | Key columns | Constraints / indexes |
|---|---|---|
| `accounts_user` | `id` PK, `email` (unique, login), `full_name`, `password` (PBKDF2 hash), `role` (`ADMIN`/`OFFICER`), `is_active`, `created_at` | unique email, check `role` valid, index on `role` |
| `applications_loanapplication` | `id` PK, `reference` (`CW-000123`, unique), applicant name/email, the 18 dataset inputs, `status`, `source`, `source_applicant_id`, `created_by` FK → user, `submitted_at`, `updated_at` | checks: credit score 300–900, DTI 0–1, age 18–75, loan amount > 0, money ≥ 0, status valid; partial unique on `source_applicant_id` for CSV imports; indexes on (`status`, `submitted_at`), `loan_purpose`, `applicant_name` |
| `predictions_prediction` | `id` PK, `application` FK (CASCADE), `recommendation` (`APPROVE`/`REJECT`), `score`, `threshold`, `model_name`, `model_version`, `explanation` JSON, `input_snapshot` JSON, `latency_ms`, `created_by` FK, `created_at` | checks: score 0–1, threshold 0–1, recommendation valid; index (`application`, `-created_at`), `recommendation`, `model_version` |
| `reviews_review` | `id` PK, `application` FK (CASCADE), `prediction` FK (PROTECT), `reviewer` FK (PROTECT), `decision` (`APPROVED`/`REJECTED`), `notes`, `agrees_with_model`, `is_override`, `created_at` | check decision valid; index (`application`, `-created_at`), `decision` |
| `core_auditevent` | `id` PK, `application` FK, `actor` FK (empty for applicant/system actions), `action` (`CREATED`/`PREDICTED`/`REVIEWED`/`OVERRIDDEN`/`NOTIFIED`), `details` JSON, `created_at` | index (`application`, `-created_at`), `action`; read-only in admin |
| `notifications_notification` | `id` PK, `application` FK (CASCADE), `kind` (`RECEIVED`/`DECISION`), `recipient`, `subject`, `body`, `status` (`SENT`/`LOGGED`/`FAILED`), `error`, `created_at` | check status valid; index (`application`, `-created_at`); read-only in admin |
| `creditwise_cache` | Django DB cache (login-lockout counters, DRF throttles shared by Gunicorn workers) | created by `createcachetable` |

## Status workflow and consistency

```
(public form) ──submit + automatic predict──┐
SUBMITTED ──predict──> PENDING_REVIEW ──officer review──> APPROVED | REJECTED ──admin override──> APPROVED | REJECTED
```

* `apps/applications/services.py` performs every transition inside `transaction.atomic()` with
  `select_for_update()` on the application row, and writes the matching `AuditEvent` in the same transaction.
* A review must reference the prediction the officer saw (`PROTECT`, so it can't be deleted).
* Predictions and reviews are append-only: re-running the model adds a row (history); the admin site cannot edit them.
* Self-service applications have `source = SELF_SERVICE` and no `created_by`; their automatic prediction has no `created_by` either.
* Decision emails are queued with `transaction.on_commit`, so an applicant is only emailed about a decision that was actually saved.
* Gender and marital status are stored for fairness monitoring only and are never passed to the model.

## Initialisation

```bash
export DATABASE_URL=postgres://creditwise:<password>@localhost:5432/creditwise
python manage.py migrate
python manage.py createcachetable
DJANGO_ADMIN_EMAIL=admin@example.com DJANGO_ADMIN_PASSWORD='<strong password>' python manage.py ensure_admin
OFFICER_PASSWORD='<strong password>' python manage.py create_officer officer@example.com --name "Loan Officer"
python manage.py import_csv_applications --limit 30 --predict   # optional demo data (labels are NOT imported)
```

The Docker entrypoint runs `wait_for_db`, `migrate`, `createcachetable` and `ensure_admin` automatically.
