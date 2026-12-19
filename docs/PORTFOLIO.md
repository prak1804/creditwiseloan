# Portfolio and resume notes

**Live demo:** https://creditwiseloan-production.up.railway.app · **Code:** https://github.com/prak1804/creditwiseloan

## One-line summary
CreditWise: a full-stack Django loan-review system where a scikit-learn model recommends, explains, and a loan officer decides.

## Resume entry

**CreditWise: Loan Approval Decision Support** · Python, Django, DRF, PostgreSQL, scikit-learn, Bootstrap 5, Chart.js, Docker, Railway
* Built and deployed a full-stack loan-review app: applicants apply online, a calibrated Random Forest scores each application
  (test ROC-AUC 0.976, F1 0.93), and loan officers record every final decision with notes and an audit trail.
* Compared Logistic Regression, Decision Tree and Random Forest with grid search, then tuned the decision threshold and evaluated
  calibration (expected calibration error 0.157 → 0.047 after Platt scaling) on held-out data.
* Added per-applicant explanations, permutation importance and a fairness audit (group approval rates, disparate impact,
  sensitive-attribute ablation and proxy check), and kept gender and marital status out of the model.
* Designed a PostgreSQL schema with check constraints and transactional workflow services; exposed a token-authenticated REST API
  that the Bootstrap/Chart.js frontend also uses.
* Shipped applicant self-service, PDF decision letters (standard-library PDF writer) and email notifications with an outbox.
* Wrote 61 Django/DRF tests plus a 32-step browser journey; containerised with Docker (Gunicorn, WhiteNoise) and deployed on Railway.

## Short version (for a projects section)
Full-stack Django + scikit-learn loan decision-support app with explainable, calibrated recommendations, human review,
fairness audit, applicant self-service, PDF letters and a REST API; 61 tests; Dockerised and live on Railway.

## Talking points for interviews
* **Why "decision support":** the label is a past approval decision, not repayment, so the model can repeat historical bias. It never decides.
* **Leakage and honesty:** unlabelled rows are never treated as rejections; `Applicant_ID` isn't a feature; calibration was decided on validation folds, not the test set.
* **Fairness:** removing gender didn't remove group gaps (age and employment disparate-impact ratios are below 0.8), which is reported rather than hidden.
* **Engineering:** transactional state changes with row locks, append-only audit trail, on-commit emails, signed expiring letter links, rate limits.

## Demo script (3 minutes)
1. Open `/apply/` and submit an application. Note the reference.
2. Sign in as an officer, open the review queue, then open the new application: model recommendation, explanation, history.
3. Record a decision. Show the decision letter and the "Applicant emails" outbox.
4. Back on `/apply/status/`, look up the reference and download the applicant's letter.
5. Finish on Analytics: model comparison, calibration, feature importance and the fairness tab.
