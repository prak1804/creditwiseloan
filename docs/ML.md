# Machine-learning methodology

> **What the model predicts:** the *historical approval decision* recorded in the dataset (1 = approved, 0 = rejected).
> It does **not** predict repayment, default or credit risk, and it never decides a loan. Every recommendation goes to a
> human loan officer, who records the final decision.

Stack: pandas, NumPy, scikit-learn (Pipeline, ColumnTransformer, GridSearchCV, permutation importance). Matplotlib and
Jupyter are used only offline for the EDA figures and notebook (`requirements-dev.txt`).

## 1. Data audit and cleaning ([full report](../reports/data_quality_report.md), [cleaning log](../reports/data_cleaning.md), [EDA notebook](../notebooks/01_eda.ipynb))

* 1,000 rows × 20 columns. Every column, the ID and the target included, has exactly 50 missing values (5%), spread over 649 rows.
* 950 labelled rows: 298 approved, 652 rejected (31.4% approval). **The 50 unlabelled rows are excluded from training and evaluation, not treated as rejections.**
* No duplicate rows. The 49 "duplicate IDs" a naive check reports are the NaN IDs. `Applicant_ID` is never a feature.
* No negative values or IQR outliers. Distributions are near-uniform with round bounds, so the data looks synthetic.
* The CSV's categories differ from the PDF (e.g. `Contract`/`Unemployed` employment, `Car` loans, `Semiurban`, `Not Graduate`, `MNC`). The CSV is treated as the source of truth.
* `Employment_Status` and `Employer_Category` contradict each other in ~170 rows (e.g. *Unemployed* with a *Government* employer). Kept and documented, because we cannot know which field is wrong. The app warns the officer when it sees this.
* The raw CSV is never modified. All cleaning is in code and applied identically at training and prediction time.

## 2. Pipeline (`ml/features.py`, `ml/train.py`)

```
raw inputs ─> FeatureEngineer ─> ColumnTransformer ─────────────────────────────> classifier ─> Platt calibration ─> threshold
              Total_Income        numeric: median impute (+ scale for LR)
              Loan_To_Income      categorical: "Missing" category + one-hot (unknown categories ignored)
              Collateral_Coverage drops: Applicant_ID, Gender, Marital_Status
              Savings_To_Loan
              Est_Monthly_Installment (loan ÷ term; no interest rate in data)
```

* Stratified split 60/20/20: train 570, validation 190, test 190 (`random_state=42`).
* Every transformer is fitted inside the Pipeline on training data only, so nothing leaks from validation or test.
* Hyper-parameters come from a 5-fold stratified grid search on the training split (scoring: ROC-AUC).

## 3. Model comparison (validation set)

| Model | CV ROC-AUC (train) | ROC-AUC | PR-AUC | F1 @ best threshold |
|---|---:|---:|---:|---:|
| Logistic Regression | 0.924 ± 0.021 | 0.923 | 0.829 | 0.803 |
| Decision Tree | 0.984 ± 0.006 | 0.965 | 0.868 | 0.938 |
| **Random Forest (selected)** | 0.987 ± 0.005 | 0.974 | 0.884 | 0.960 |

**Selection rule:** highest mean of validation ROC-AUC and PR-AUC (threshold-free and robust to the 31/69 imbalance), with the simpler model
preferred if within 0.01. Accuracy alone was not used. The tree models beat logistic regression by a wide margin because the labels
follow sharp thresholds on credit score (~660) and DTI (~0.40), another sign of synthetic data.

## 4. Threshold and calibration

* **Threshold:** maximises F1 on the validation set, giving **0.37**. Approval is the minority class, so 0.5 would under-approve.
* **Calibration:** the raw forest scores were poorly calibrated (validation ECE 0.16). Platt scaling was chosen using
  5-fold cross-fitting **within the validation set** (Brier 0.066 → 0.035), so the test set played no part in the decision.
  On the test set: Brier 0.070 → 0.045, ECE 0.157 → 0.047.
* With 190 test rows these estimates are noisy, so the UI calls the number a **model score**, not a guaranteed probability.

## 5. Final held-out test results (190 rows, used once)

| Metric | Value |
|---|---:|
| ROC-AUC | 0.976 |
| PR-AUC | 0.930 |
| Precision | 0.892 |
| Recall | 0.967 |
| F1 | 0.928 |
| Accuracy | 0.953 (always-reject baseline: 0.684) |
| Confusion matrix | TN 123 · FP 7 · FN 2 · TP 58 |

Details: [reports/model_evaluation.md](../reports/model_evaluation.md) · figures in `reports/figures/` (ROC, PR, confusion matrix, calibration, threshold).

## 6. Explainability (`ml/explain.py`, `ml/model.py`)

* **Global:** permutation importance, which is the drop in test ROC-AUC when one input is shuffled (20 repeats). Credit score (0.27) and DTI (0.19)
  dominate, followed by applicant income (0.03). Every other input has importance ≈ 0.
* **Per applicant:** single-feature substitution. Each input is swapped for a typical training value (median or mode) and the
  model is re-scored. The change is shown as that input's contribution, with a plain-language summary.
* **Limitation:** when a score is far from the threshold, no single swap moves it much, and the UI says so. Effects overlap and don't add up to the score.
* Explanations describe **model behaviour**, not causes, and are not the reasons a bank must use. The UI states this next to every explanation.

## 7. Fairness ([full report](../reports/fairness_report.md))

Out-of-fold predictions (5-fold CV over all 950 labelled rows), at the deployed threshold:

| Attribute | Parity gap (model approval rate) | Disparate-impact ratio | TPR gap |
|---|---:|---:|---:|
| Gender | 0.046 | 0.88 | 0.019 |
| Marital status | 0.051 | 0.87 | 0.003 |
| Age band | 0.118 | **0.71** | 0.020 |
| Property area | 0.028 | 0.92 | 0.056 |
| Education | 0.040 | 0.89 | 0.014 |
| Employment status | 0.153 | **0.65** | 0.015 |

* Gender and marital status are **not model inputs**. Adding them barely changes the gaps (Gender parity gap 0.046 → 0.048),
  because the gaps already exist in the historical labels. **Removing a sensitive attribute doesn't make a model fair.**
* A proxy test (predicting gender from the model's inputs) gives ROC-AUC 0.48, so there is little *linear* proxy signal. That doesn't rule out bias.
* Age band and employment status fall below the four-fifths rule of thumb and would need review before any real use.
* **We do not claim the model is unbiased.** These numbers describe a small, apparently synthetic dataset.

## 8. Limitations

* Small dataset (950 labelled rows): metrics carry roughly ±0.03–0.05 uncertainty.
* The data appears synthetic and inconsistent in places. Real-world performance is unknown.
* The label is a past human decision, so the model learns and can repeat historical bias.
* No interest rate, repayment history or outcome data exist, so no risk estimate is possible.
* Scores are approximate even after calibration. Recommendations always need human review.

## Reproduce

```bash
pip install -r requirements-dev.txt
./scripts/run_ml_pipeline.sh     # audit → train → explain → fairness → EDA notebook
```
