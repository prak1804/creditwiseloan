# Data Cleaning Decisions

The raw file `data/raw/loan_approval_data.csv` is **never modified** (SHA-256 `7045ee59…57b7ec99`).
All cleaning happens in memory inside `ml/data.py` and the Scikit-learn pipeline in `ml/features.py`,
so exactly the same rules are applied at training time and at prediction time in the web app.

| # | Issue found in audit | Decision | Where |
|---|---|---|---|
| 1 | 50 rows have no `Loan_Approved` label | Excluded from training/validation/test. **Not** treated as rejections. Kept aside as "unlabelled"; the model scores them only for illustration in the notebook. | `ml/data.py::split_labelled` |
| 2 | Target stored as `Yes`/`No` (PDF says 1/0) | Mapped `Yes→1`, `No→0` | `ml/data.py` |
| 3 | `Applicant_ID` is an identifier (50 missing) | Never used as a feature. The 49 "duplicate IDs" from a naive check are NaN IDs, not repeated applicants. | `ml/config.py` |
| 4 | ~5% missing values in every feature column, spread over 649 rows | Rows are **not** dropped (that would discard 68% of data). Numeric: median imputation. Categorical: explicit `"Missing"` category, so missingness itself can be learned and is visible. Imputers are fitted on the training split only. | `ml/features.py::build_preprocessor` |
| 5 | No exact duplicate rows (with or without ID) | Nothing removed | — |
| 6 | No negative values, no IQR outliers; values bounded and near-uniform | No clipping or outlier removal. Documented as a sign of synthetic data. | — |
| 7 | 2 `Coapplicant_Income` values below 10 | Kept as recorded (cannot verify); noted as implausible. | — |
| 8 | Category vocabulary differs from the PDF (e.g. `Contract`, `Car`, `Semiurban`, `Not Graduate`, `MNC`) | CSV categories are used as-is; the app's form and API accept the CSV vocabulary. Unseen categories at prediction time are ignored by the one-hot encoder (`handle_unknown="ignore"`), and the API rejects values outside the allowed choices. | `ml/features.py`, `applications/choices.py` |
| 9 | No case/whitespace category variants | Defensive `strip()` and empty→missing conversion kept for new inputs | `ml/data.py::normalise_categories` |
| 10 | `Employment_Status` and `Employer_Category` contradict each other in ~170 rows (e.g. Unemployed + Government employer), and 88 "Unemployed" applicants report income | Kept: we cannot know which field is wrong. Both features are used; this is listed as a data limitation. | `reports/data_quality_report.md` |
| 11 | Sensitive attributes `Gender`, `Marital_Status` | Stored but **excluded from model inputs**. Fairness is still audited on them (excluding them does not guarantee fairness). | `ml/config.py::SENSITIVE_FEATURES` |
| 12 | Integer-like columns stored as float due to NaN | Kept numeric; no rounding needed (all observed values are integers) | — |
