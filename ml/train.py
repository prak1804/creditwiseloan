"""Phase 2: reproducible training, model comparison, threshold and calibration selection.

Run:  python -m ml.train
Outputs: ml/artifacts/creditwise_model.joblib, ml/artifacts/model_metadata.json,
         ml/artifacts/model_comparison.json, reports/model_evaluation.md, reports/figures/*.png
"""
from __future__ import annotations

import datetime as dt
import json
import platform

import joblib
import numpy as np
import pandas as pd
import sklearn
from sklearn.ensemble import RandomForestClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.model_selection import GridSearchCV, StratifiedKFold, train_test_split
from sklearn.tree import DecisionTreeClassifier

from . import config
from .data import features_and_target, load_raw, split_labelled
from .evaluate import (best_f1_threshold, classification_metrics, expected_calibration_error, plot_calibration,
                       plot_confusion, plot_roc_pr, plot_threshold, threshold_table)
from .features import build_pipeline
from .model import CreditWiseModel, PlattCalibrator

try:
    from xgboost import XGBClassifier
except ImportError:  # optional
    XGBClassifier = None

RS = config.RANDOM_STATE


def candidates():
    c = {
        "Logistic Regression": (LogisticRegression(max_iter=2000), True,
                                {"model__C": [0.01, 0.1, 1.0, 10.0]}),
        "Decision Tree": (DecisionTreeClassifier(random_state=RS), False,
                          {"model__max_depth": [3, 4, 5, 6, 8], "model__min_samples_leaf": [5, 10, 20]}),
        "Random Forest": (RandomForestClassifier(n_estimators=300, random_state=RS, n_jobs=-1), False,
                          {"model__max_depth": [4, 6, 10, None], "model__min_samples_leaf": [1, 5, 10]}),
    }
    if XGBClassifier is not None:
        c["XGBoost"] = (XGBClassifier(n_estimators=300, learning_rate=0.05, eval_metric="logloss", random_state=RS, n_jobs=2), False,
                        {"model__max_depth": [2, 3, 4], "model__subsample": [0.8, 1.0], "model__min_child_weight": [1, 5]})
    return c


def split(X, y):
    X_tmp, X_test, y_tmp, y_test = train_test_split(X, y, test_size=0.20, stratify=y, random_state=RS)
    X_train, X_val, y_train, y_val = train_test_split(X_tmp, y_tmp, test_size=0.25, stratify=y_tmp, random_state=RS)
    return X_train, X_val, X_test, y_train, y_val, y_test


def main():
    config.ARTIFACT_DIR.mkdir(parents=True, exist_ok=True); config.FIGURE_DIR.mkdir(parents=True, exist_ok=True)
    labelled, unlabelled = split_labelled(load_raw())
    X, y = features_and_target(labelled)
    X_train, X_val, X_test, y_train, y_val, y_test = split(X, y)
    print(f"train={len(X_train)} val={len(X_val)} test={len(X_test)} unlabelled_excluded={len(unlabelled)}")

    cv = StratifiedKFold(n_splits=5, shuffle=True, random_state=RS)
    results, fitted, val_curves = {}, {}, {}
    for name, (est, scale, grid) in candidates().items():
        gs = GridSearchCV(build_pipeline(est, scale=scale), grid, scoring="roc_auc", cv=cv, n_jobs=1, refit=True)
        gs.fit(X_train, y_train)
        p_val = gs.best_estimator_.predict_proba(X_val)[:, 1]
        thr = best_f1_threshold(y_val, p_val)
        results[name] = {
            "best_params": {k.replace("model__", ""): v for k, v in gs.best_params_.items()},
            "cv_roc_auc_mean": round(float(gs.best_score_), 4),
            "cv_roc_auc_std": round(float(gs.cv_results_["std_test_score"][gs.best_index_]), 4),
            "validation_at_0.5": classification_metrics(y_val, p_val, 0.5),
            "validation_at_best_f1_threshold": classification_metrics(y_val, p_val, thr),
            "validation_ece": expected_calibration_error(y_val, p_val),
        }
        fitted[name] = gs.best_estimator_; val_curves[name] = (y_val.values, p_val)
        print(f"{name:20s} cv_auc={gs.best_score_:.4f} val_auc={results[name]['validation_at_0.5']['roc_auc']:.4f} "
              f"val_f1@{thr}={results[name]['validation_at_best_f1_threshold']['f1']:.4f}")

    # Selection: highest validation ROC-AUC + PR-AUC (threshold-free, robust to imbalance); prefer simpler model
    # when within 0.01 ROC-AUC because simpler models are easier to explain and audit.
    complexity = {"Logistic Regression": 0, "Decision Tree": 1, "Random Forest": 2, "XGBoost": 3}
    score = {n: (r["validation_at_0.5"]["roc_auc"] + r["validation_at_0.5"]["pr_auc"]) / 2 for n, r in results.items()}
    top = max(score.values())
    selected = min([n for n in score if score[n] >= top - 0.01], key=lambda n: complexity[n])
    pipe = fitted[selected]
    print("selected:", selected, "| scores", {k: round(v, 4) for k, v in score.items()})

    # Calibration assessment on validation (raw) and on test (raw vs Platt fitted on validation).
    p_val = pipe.predict_proba(X_val)[:, 1]
    p_test_raw = pipe.predict_proba(X_test)[:, 1]
    cal = PlattCalibrator().fit(p_val, y_val)
    p_test_cal = cal.transform(p_test_raw)
    calib = {
        "validation_raw": {"brier": classification_metrics(y_val, p_val)["brier"], "ece": expected_calibration_error(y_val, p_val)},
        "test_raw": {"brier": classification_metrics(y_test, p_test_raw)["brier"], "ece": expected_calibration_error(y_test, p_test_raw)},
        "test_platt": {"brier": classification_metrics(y_test, p_test_cal)["brier"], "ece": expected_calibration_error(y_test, p_test_cal)},
    }
    # Decide on calibration using the validation set only (5-fold cross-fitted Platt), so the test set
    # is not used for any modelling decision. Test numbers are reported for transparency only.
    raw_b, cal_b = [], []
    for tr, te in StratifiedKFold(5, shuffle=True, random_state=RS).split(p_val.reshape(-1, 1), y_val):
        c_ = PlattCalibrator().fit(p_val[tr], y_val.values[tr])
        raw_b.append(np.mean((p_val[te] - y_val.values[te]) ** 2)); cal_b.append(np.mean((c_.transform(p_val[te]) - y_val.values[te]) ** 2))
    calib["validation_crossfit"] = {"brier_raw": round(float(np.mean(raw_b)), 4), "brier_platt": round(float(np.mean(cal_b)), 4)}
    use_cal = calib["validation_crossfit"]["brier_platt"] < calib["validation_crossfit"]["brier_raw"] - 0.002
    calib["decision"] = ("Platt calibration applied (lower cross-fitted validation Brier score)" if use_cal
                         else "Raw model scores kept: cross-fitted Platt calibration did not improve the validation Brier score")
    calibrator = cal if use_cal else None
    p_val_final = cal.transform(p_val) if use_cal else p_val
    threshold = best_f1_threshold(y_val, p_val_final)
    p_test = p_test_cal if use_cal else p_test_raw

    test_metrics = classification_metrics(y_test, p_test, threshold)
    test_at_05 = classification_metrics(y_test, p_test, 0.5)
    val_metrics = classification_metrics(y_val, p_val_final, threshold)
    print("test:", {k: test_metrics[k] for k in ["accuracy", "precision", "recall", "f1", "roc_auc", "pr_auc"]})

    background = X_train.sample(n=min(100, len(X_train)), random_state=RS).reset_index(drop=True)
    model = CreditWiseModel(pipeline=pipe, threshold=threshold, model_name=selected, calibrator=calibrator, background=background)
    joblib.dump(model, config.MODEL_FILE, compress=3)

    # figures
    F = config.FIGURE_DIR
    plot_roc_pr(val_curves, F / "roc_curves.png", F / "pr_curves.png")
    plot_confusion(test_metrics["confusion_matrix"], f"{selected} — test set (t={threshold:.2f})", F / "confusion_matrix_test.png")
    plot_calibration({"validation (raw)": (y_val.values, p_val), "test (raw)": (y_test.values, p_test_raw), "test (Platt)": (y_test.values, p_test_cal)}, F / "calibration_curve.png")
    plot_threshold(y_val.values, p_val_final, threshold, F / "threshold_analysis.png")

    # baseline: always-reject (majority class) to put accuracy into perspective
    baseline_acc = round(float(1 - y_test.mean()), 4)
    feature_schema = {
        "numeric": {c: {"min_observed": float(X[c].min()), "max_observed": float(X[c].max()), "median": float(X[c].median()),
                        "allowed_range": list(config.NUMERIC_RANGES[c])} for c in config.NUMERIC_FEATURES},
        "categorical": {c: sorted(X[c].dropna().unique().tolist()) for c in config.CATEGORICAL_FEATURES},
        "used_by_model": config.MODEL_NUMERIC + config.MODEL_CATEGORICAL,
        "engineered": config.ENGINEERED_FEATURES,
        "excluded_sensitive": config.SENSITIVE_FEATURES,
        "excluded_identifier": [config.ID_COL],
    }
    metadata = {
        "model_version": config.MODEL_VERSION,
        "model_name": selected,
        "training_date": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
        "target_definition": "Historical loan approval decision (1 = Approved, 0 = Rejected). NOT repayment or default.",
        "dataset": {"file": "data/raw/loan_approval_data.csv", "rows": int(len(labelled) + len(unlabelled)),
                    "labelled_rows": int(len(labelled)), "unlabelled_rows_excluded": int(len(unlabelled)),
                    "approval_rate_labelled": round(float(y.mean()), 4)},
        "split": {"strategy": "stratified 60/20/20 train/validation/test", "random_state": RS,
                  "train": int(len(X_train)), "validation": int(len(X_val)), "test": int(len(X_test))},
        "training_config": {"selection_rule": "max mean(validation ROC-AUC, PR-AUC); simpler model preferred within 0.01",
                            "cv": "5-fold stratified grid search on the training split (scoring ROC-AUC)",
                            "best_params": results[selected]["best_params"],
                            "threshold_rule": "maximise F1 on validation set", "decision_threshold": threshold,
                            "calibration": calib["decision"], "calibrated": bool(use_cal), "score_space": model.space},
        "feature_schema": feature_schema,
        "metrics": {"validation": val_metrics, "test": test_metrics, "test_at_threshold_0.5": test_at_05,
                    "test_majority_class_baseline_accuracy": baseline_acc},
        "calibration": calib,
        "threshold_table_validation": threshold_table(y_val.values, p_val_final),
        "model_comparison": results,
        "environment": {"python": platform.python_version(), "scikit_learn": sklearn.__version__, "pandas": pd.__version__, "numpy": np.__version__},
    }
    config.METADATA_FILE.write_text(json.dumps(metadata, indent=2))
    (config.ARTIFACT_DIR / "model_comparison.json").write_text(json.dumps(results, indent=2))
    write_report(metadata)
    return metadata


def write_report(m: dict):
    r = m["model_comparison"]; t = m["metrics"]["test"]; v = m["metrics"]["validation"]; c = m["calibration"]
    L = ["# Model Evaluation Report", "", f"_Generated by `python -m ml.train` on {m['training_date']}. Model version **{m['model_version']}**._", "",
         "> The target is the **historical approval decision**, not loan repayment or default. The model reproduces past approval patterns; "
         "it does not measure credit risk. Predictions are decision-support recommendations for a human loan officer.", "",
         "## Data and split", f"* Labelled rows used: {m['dataset']['labelled_rows']} (unlabelled rows excluded: {m['dataset']['unlabelled_rows_excluded']}).",
         f"* Split: {m['split']['strategy']} → train {m['split']['train']}, validation {m['split']['validation']}, test {m['split']['test']}.",
         f"* Features: {len(m['feature_schema']['used_by_model'])} raw inputs + {len(m['feature_schema']['engineered'])} engineered ratios. "
         f"Excluded: `{', '.join(m['feature_schema']['excluded_identifier'] + m['feature_schema']['excluded_sensitive'])}`.",
         "* All imputation, scaling and encoding are fitted inside the pipeline on the training split only (no leakage).", "",
         "## Model comparison (validation set, threshold 0.5 unless stated)", "",
         "| Model | CV ROC-AUC (train) | Val ROC-AUC | Val PR-AUC | Val F1 @0.5 | Val F1 @best t | best t | Val Brier | Val ECE |", "|---|---|---:|---:|---:|---:|---:|---:|---:|"]
    for n, x in r.items():
        a, b = x["validation_at_0.5"], x["validation_at_best_f1_threshold"]
        L.append(f"| {n}{' **(selected)**' if n == m['model_name'] else ''} | {x['cv_roc_auc_mean']} ± {x['cv_roc_auc_std']} | {a['roc_auc']} | {a['pr_auc']} | {a['f1']} | {b['f1']} | {b['threshold']} | {a['brier']} | {x['validation_ece']} |")
    L += ["", "Hyper-parameters chosen by 5-fold CV: " + "; ".join(f"**{n}** {x['best_params']}" for n, x in r.items()), "",
          f"**Selection rule:** {m['training_config']['selection_rule']}. Selected: **{m['model_name']}**.", "",
          "## Threshold selection", f"The decision threshold was chosen on the validation set to maximise F1 (approval is the minority class, so 0.5 under-approves): **t = {m['training_config']['decision_threshold']}**. "
          "See `figures/threshold_analysis.png` and the table in `model_metadata.json`.", "",
          "## Calibration", f"* Validation (raw): Brier {c['validation_raw']['brier']}, ECE {c['validation_raw']['ece']}",
          f"* Test (raw): Brier {c['test_raw']['brier']}, ECE {c['test_raw']['ece']}", f"* Validation, 5-fold cross-fitted: Brier raw {c['validation_crossfit']['brier_raw']} vs Platt {c['validation_crossfit']['brier_platt']} (used for the decision)",
          f"* Test (Platt, fitted on validation): Brier {c['test_platt']['brier']}, ECE {c['test_platt']['ece']}",
          f"* Decision: {c['decision']}.",
          "* With only ~190 test rows the ECE estimate is noisy (±0.03 or more). The app therefore labels the number as a **model score**, "
          "and describes it as an approximate approval likelihood under historical patterns, not a guaranteed probability.", "",
          "## Final test-set performance (held out, used once)", "", "| Metric | Validation | Test |", "|---|---:|---:|"]
    for k in ["accuracy", "balanced_accuracy", "precision", "recall", "f1", "roc_auc", "pr_auc", "brier"]:
        L.append(f"| {k} | {v[k]} | {t[k]} |")
    cm = t["confusion_matrix"]
    L += ["", f"Test confusion matrix @t={t['threshold']}: TN={cm['tn']}, FP={cm['fp']}, FN={cm['fn']}, TP={cm['tp']}.",
          f"Majority-class baseline accuracy (always reject): {m['metrics']['test_majority_class_baseline_accuracy']}.", "",
          "## Limitations",
          "* Small dataset (950 labelled rows; 190 test rows), so metrics carry wide uncertainty (roughly ±0.03–0.05 on ROC-AUC).",
          "* The data appear synthetic (near-uniform distributions, inconsistent employment fields); performance on real applications is unknown.",
          "* Credit score and DTI dominate. The model mirrors historical decisions, including any bias in them.",
          "* No information about interest rate, repayment history or actual default exists, so the model cannot estimate risk.", "",
          "Figures: `figures/roc_curves.png`, `figures/pr_curves.png`, `figures/confusion_matrix_test.png`, `figures/calibration_curve.png`, `figures/threshold_analysis.png`."]
    (config.REPORT_DIR / "model_evaluation.md").write_text("\n".join(L))


if __name__ == "__main__":
    main()
