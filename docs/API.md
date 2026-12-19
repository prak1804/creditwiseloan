# API reference

Base path `/api/`. JSON in and out. Built with Django REST Framework; while signed in, every endpoint can
also be explored in the browser (DRF browsable API).

## Authentication

* **Browser:** Django session cookie. Unsafe methods need the `X-CSRFToken` header (the frontend sends it).
* **Other clients:** `POST /api/auth/token/` with `{"email", "password"}` returns `{"token"}`; send `Authorization: Token <token>`.
* Every endpoint except `/api/health/` and `/api/auth/token/` requires an active Admin or Loan Officer account.
* Throttles: 600 requests/min per user, 60 predictions/min, 10 token requests/min, 60/min anonymous (configurable by env).

## Errors

All errors share one envelope; internal errors never expose stack traces:

```json
{"error": {"code": "invalid", "message": "Validation failed.", "details": {"credit_score": ["Ensure this value is less than or equal to 900."]}}}
```

| Status | When |
|---|---|
| 400 | validation failed (`details` maps fields to messages) |
| 401/403 | not signed in, inactive user, CSRF failure, or not allowed (e.g. an officer re-reviewing a decided application) |
| 404 | unknown application or no prediction yet |
| 409 | workflow conflict (review before a prediction exists) |
| 429 | throttled |
| 503 | model artifact unavailable (nothing is saved) |

## Endpoints

| Method | Path | Description |
|---|---|---|
| GET | `/api/health/` | Public. `{"status": "ok", "database": {...}, "model": {"loaded": true, "version": "1.0.0"}}`; 503 when degraded |
| POST | `/api/auth/token/` | Exchange credentials for an API token |
| GET | `/api/auth/me/` | Current user and role |
| GET | `/api/applications/` | Paginated list. Query: `search` (name, email, reference), `status` (comma-separated), `recommendation` (`APPROVE`/`REJECT`), `loan_purpose`, `property_area`, `source`, `ordering` (`submitted_at`, `loan_amount`, `credit_score`, `applicant_name`, `status`, prefix `-` for descending), `page`, `page_size` (≤100) |
| POST | `/api/applications/` | Create an application (fields below). Returns 201 with `reference` and `status: SUBMITTED` |
| GET | `/api/applications/{id}/` | Detail including `latest_prediction` and `latest_review` |
| POST | `/api/applications/{id}/predict/` | Runs the trained pipeline, stores and returns a prediction (201). Moves status to `PENDING_REVIEW` |
| GET | `/api/applications/{id}/prediction/` | Latest prediction with explanation (404 if none) |
| GET | `/api/applications/{id}/predictions/` | Prediction history (newest first) |
| POST | `/api/applications/{id}/review/` | `{"decision": "APPROVED"|"REJECTED", "notes": "≥10 chars"}`. Officers: only while `PENDING_REVIEW`; Admins may override a final decision |
| GET | `/api/applications/{id}/reviews/` | Review history |
| GET | `/api/applications/{id}/audit/` | Audit trail (actor is `Applicant` or `System` for actions without a staff user) |
| GET | `/api/applications/{id}/notifications/` | Emails sent to the applicant: kind, recipient, subject, body, status (`SENT`/`LOGGED`/`FAILED`) |
| GET | `/api/dashboard/summary/` | Live statistics computed from database records |
| GET | `/api/model/metrics/` | Evaluation metrics, model comparison, threshold table, calibration, permutation importance, fairness |

### Application fields

| Field | Type / rule |
|---|---|
| `applicant_name` | string, required (≥ 2 characters) |
| `applicant_email` | email, optional |
| `applicant_income`, `coapplicant_income` | decimal ≥ 0 (monthly) |
| `employment_status` | `Salaried`, `Self-employed`, `Contract`, `Unemployed` |
| `employer_category` | `Government`, `Private`, `MNC`, `Business`, `Unemployed` |
| `age` | 18–75 |
| `marital_status` | `Married`, `Single` (stored for fairness monitoring; not a model input) |
| `dependents` | 0–10 |
| `education_level` | `Graduate`, `Not Graduate` |
| `gender` | `Male`, `Female` (stored for fairness monitoring; not a model input) |
| `property_area` | `Urban`, `Semiurban`, `Rural` |
| `credit_score` | 300–900 |
| `existing_loans` | 0–20 |
| `dti_ratio` | 0–1, up to 3 decimals |
| `savings`, `collateral_value` | decimal ≥ 0 |
| `loan_amount` | decimal > 0 |
| `loan_term` | one of 12, 24, 36, 48, 60, 72, 84 (months) |
| `loan_purpose` | `Home`, `Car`, `Education`, `Personal`, `Business` |

### Example

```bash
TOKEN=$(curl -s -X POST localhost:8000/api/auth/token/ -H 'Content-Type: application/json' \
  -d '{"email":"officer@example.com","password":"..."}' | python -c 'import sys,json;print(json.load(sys.stdin)["token"])')
curl -s -X POST localhost:8000/api/applications/ -H "Authorization: Token $TOKEN" -H 'Content-Type: application/json' -d '{
  "applicant_name":"Priya Sharma","applicant_income":14500,"coapplicant_income":4200,"employment_status":"Salaried",
  "employer_category":"Private","age":34,"marital_status":"Married","dependents":1,"education_level":"Graduate",
  "gender":"Female","property_area":"Urban","credit_score":760,"existing_loans":1,"dti_ratio":0.22,"savings":12500,
  "collateral_value":30000,"loan_amount":20000,"loan_term":48,"loan_purpose":"Home"}'
curl -s -X POST localhost:8000/api/applications/1/predict/ -H "Authorization: Token $TOKEN"
```

Prediction response (abridged):

```json
{"id": 1, "recommendation": "APPROVE", "score": 0.99, "threshold": 0.37, "model_name": "Random Forest", "model_version": "1.0.0",
 "explanation": {"method": "single-feature substitution with typical training values",
   "contributions": [{"feature": "DTI_Ratio", "value": 0.024}, ...],
   "summary": ["The debt-to-income ratio (0.22) moved the model's score towards approval by about 2.4 percentage points ..."],
   "disclaimer": "Contributions describe how the model's score responded ... not causal ..."}}
```

## Public applicant pages (HTML, not part of the JSON API)

| Method | Path | Description |
|---|---|---|
| GET/POST | `/apply/` | Application form. Server-side validation, honeypot field, 5 submissions per hour per IP (429 after that). Saves with `source = SELF_SERVICE`, runs the model, emails a confirmation |
| GET | `/apply/submitted/` | Confirmation with the reference (once, from the session) |
| GET/POST | `/apply/status/` | Status lookup by reference + email; the same "not found" message whichever is wrong; 20 lookups per hour per IP |
| GET | `/apply/letter/<token>/` | Decision letter PDF. The token is signed and expires after 7 days |
| GET | `/applications/{id}/letter.pdf` | Decision letter for signed-in staff (404 until a final decision exists) |

Application detail responses also include `source_display` and `letter_url` (set once a final decision exists).
