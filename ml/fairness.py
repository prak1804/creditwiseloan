"""Phase 3b: group fairness analysis with pandas + scikit-learn metrics.

* Out-of-fold (5-fold CV) predictions on all 950 labelled rows with the selected model configuration,
  so every group metric is computed on predictions for rows the model did not train on, with larger
  groups than the 190-row test set allows. Test-set group metrics are reported too.
* Sensitive attributes (Gender, Marital_Status) are not model inputs. An ablation retrains with them
  included, and a proxy test checks how well the remaining features predict Gender.

This is an audit of *model behaviour against historical labels*. Historical labels may themselves be
biased, so matching them is not evidence of fairness.

Run:  python -m ml.fairness
"""
from __future__ import annotations

import json

import joblib
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from sklearn.base import clone
from sklearn.compose import ColumnTransformer
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import confusion_matrix, roc_auc_score
from sklearn.model_selection import StratifiedKFold, cross_val_predict
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler

from . import config
from .data import features_and_target, load_raw, split_labelled
from .explain import test_split
from .features import FeatureEngineer

MIN_GROUP = 30  # groups smaller than this are reported but flagged as too small for conclusions
GROUP_COLS = ["Gender", "Marital_Status", "Age_Band", "Property_Area", "Education_Level", "Employment_Status"]


def add_age_band(X: pd.DataFrame) -> pd.DataFrame:
    X = X.copy()
    X["Age_Band"] = pd.cut(X["Age"], [0, 29, 44, 200], labels=["<30", "30-44", "45+"]).astype(object)
    return X


def group_metrics(df: pd.DataFrame, col: str) -> dict:
    rows = {}
    for g, d in df.groupby(df[col].fillna("Missing")):
        tn, fp, fn, tp = confusion_matrix(d.y, d.pred, labels=[0, 1]).ravel()
        rows[str(g)] = {
            "n": int(len(d)), "sufficient_sample": bool(len(d) >= MIN_GROUP),
            "actual_approval_rate": round(float(d.y.mean()), 4),
            "predicted_approval_rate": round(float(d.pred.mean()), 4),
            "tpr": round(tp / (tp + fn), 4) if tp + fn else None,
            "fpr": round(fp / (fp + tn), 4) if fp + tn else None,
            "precision": round(tp / (tp + fp), 4) if tp + fp else None,
            "accuracy": round(float((d.y == d.pred).mean()), 4),
        }
    ok = {k: v for k, v in rows.items() if v["sufficient_sample"] and k != "Missing"}
    sr = [v["predicted_approval_rate"] for v in ok.values()]
    tpr = [v["tpr"] for v in ok.values() if v["tpr"] is not None]
    fpr = [v["fpr"] for v in ok.values() if v["fpr"] is not None]
    summary = {
        "demographic_parity_difference": round(max(sr) - min(sr), 4) if sr else None,
        "disparate_impact_ratio": round(min(sr) / max(sr), 4) if sr and max(sr) > 0 else None,
        "equal_opportunity_difference": round(max(tpr) - min(tpr), 4) if tpr else None,
        "fpr_difference": round(max(fpr) - min(fpr), 4) if fpr else None,
    }
    return {"groups": rows, "summary": summary}


def sensitive_pipeline(est):
    """Same preprocessing, but WITH Gender and Marital_Status as inputs (for the ablation only)."""
    num = config.MODEL_NUMERIC + config.ENGINEERED_FEATURES
    pre = ColumnTransformer([
        ("num", Pipeline([("impute", SimpleImputer(strategy="median"))]), num),
        ("cat", Pipeline([("impute", SimpleImputer(strategy="constant", fill_value="Missing")),
                          ("onehot", OneHotEncoder(handle_unknown="ignore", sparse_output=False))]), config.CATEGORICAL_FEATURES),
    ])
    return Pipeline([("engineer", FeatureEngineer()), ("preprocess", pre), ("model", est)])


def main():
    model = joblib.load(config.MODEL_FILE)
    labelled, _ = split_labelled(load_raw())
    X, y = features_and_target(labelled)
    X = X.reset_index(drop=True); y = y.reset_index(drop=True)
    cv = StratifiedKFold(5, shuffle=True, random_state=config.RANDOM_STATE)

    oof = cross_val_predict(clone(model.pipeline), X, y, cv=cv, method="predict_proba")[:, 1]
    oof_df = add_age_band(X).assign(y=y.values, score=oof, pred=(oof >= model.threshold).astype(int))

    X_test, y_test = test_split()
    test_df = add_age_band(X_test).assign(y=y_test.values, pred=model.predict(X_test))

    oof_sens = cross_val_predict(sensitive_pipeline(clone(model.pipeline.named_steps["model"])), X, y, cv=cv, method="predict_proba")[:, 1]
    sens_df = add_age_band(X).assign(y=y.values, pred=(oof_sens >= model.threshold).astype(int))

    # proxy test: can the model's own inputs predict Gender?
    g = X["Gender"].notna()
    proxy_X = X.loc[g, config.MODEL_NUMERIC + config.MODEL_CATEGORICAL]
    proxy_y = (X.loc[g, "Gender"] == "Female").astype(int)
    proxy_pipe = Pipeline([("pre", ColumnTransformer([
        ("num", Pipeline([("i", SimpleImputer(strategy="median")), ("s", StandardScaler())]), config.MODEL_NUMERIC),
        ("cat", Pipeline([("i", SimpleImputer(strategy="constant", fill_value="Missing")), ("o", OneHotEncoder(handle_unknown="ignore"))]), config.MODEL_CATEGORICAL)])),
        ("lr", LogisticRegression(max_iter=2000))])
    proxy_auc = roc_auc_score(proxy_y, cross_val_predict(proxy_pipe, proxy_X, proxy_y, cv=cv, method="predict_proba")[:, 1])

    result = {
        "model_version": model.version, "threshold": model.threshold, "min_group_size_for_conclusions": MIN_GROUP,
        "method": "Out-of-fold predictions (5-fold stratified CV) on all labelled rows with the selected model configuration",
        "overall": {"n": int(len(oof_df)), "actual_approval_rate": round(float(y.mean()), 4),
                    "predicted_approval_rate": round(float(oof_df.pred.mean()), 4), "oof_roc_auc": round(float(roc_auc_score(y, oof)), 4)},
        "by_group_oof": {c: group_metrics(oof_df, c) for c in GROUP_COLS},
        "by_group_test": {c: group_metrics(test_df, c) for c in GROUP_COLS},
        "ablation_with_sensitive_features": {c: group_metrics(sens_df, c)["summary"] for c in ["Gender", "Marital_Status"]},
        "proxy_check": {"target": "Gender (Female vs Male)", "features": "model inputs only",
                        "cv_roc_auc": round(float(proxy_auc), 4),
                        "interpretation": "ROC-AUC near 0.5 means the model inputs carry little linear information about Gender in this dataset; it does not rule out non-linear proxies or bias in the labels."},
        "notes": [
            "Gender and Marital_Status are excluded from the model, but excluding them does not guarantee fair outcomes.",
            "Differences in historical approval rates between groups are reproduced by any model that fits the labels well.",
            "Groups with fewer than 30 rows are flagged; their metrics are too noisy for conclusions.",
            "The dataset appears synthetic; these results describe this dataset, not any real lending population.",
            "This analysis does not establish that the model is unbiased.",
        ],
    }
    (config.ARTIFACT_DIR / "fairness_report.json").write_text(json.dumps(result, indent=2))
    plot(result); write_md(result)
    for c in GROUP_COLS:
        print(c, result["by_group_oof"][c]["summary"])
    print("proxy auc", proxy_auc, "ablation", result["ablation_with_sensitive_features"])


def plot(r):
    fig, axes = plt.subplots(2, 3, figsize=(13, 7))
    for ax, c in zip(axes.flat, GROUP_COLS):
        g = {k: v for k, v in r["by_group_oof"][c]["groups"].items() if k != "Missing"}
        names = list(g); x = np.arange(len(names)); w = .38
        ax.bar(x - w / 2, [g[n]["actual_approval_rate"] for n in names], w, label="historical (actual)", color="#9aa3ad")
        ax.bar(x + w / 2, [g[n]["predicted_approval_rate"] for n in names], w, label="model (predicted)", color="#2b4c7e")
        ax.set_xticks(x); ax.set_xticklabels([f"{n}\n(n={g[n]['n']})" for n in names], fontsize=7); ax.set_ylim(0, .6); ax.set_title(c)
    axes.flat[0].legend(fontsize=7)
    fig.suptitle("Approval rate by group: historical labels vs model recommendations (out-of-fold)"); fig.tight_layout()
    fig.savefig(config.FIGURE_DIR / "fairness_selection_rates.png", dpi=110); plt.close(fig)


def write_md(r):
    L = ["# Fairness Analysis", "", "_Generated by `python -m ml.fairness`._", "",
         "> This analysis audits how the model's recommendations differ across groups. It does **not** show the model is unbiased. "
         "The labels are historical approval decisions, which may contain bias that a well-fitting model reproduces.", "",
         f"Method: {r['method']}. Decision threshold {r['threshold']}. Overall: n={r['overall']['n']}, historical approval rate "
         f"{r['overall']['actual_approval_rate']:.1%}, model approval rate {r['overall']['predicted_approval_rate']:.1%}, OOF ROC-AUC {r['overall']['oof_roc_auc']}.", "",
         "## Summary by attribute (groups with n ≥ 30, excluding 'Missing')", "",
         "| Attribute | Demographic parity diff. | Disparate impact ratio | Equal opportunity diff. (TPR) | FPR diff. |", "|---|---:|---:|---:|---:|"]
    for c, d in r["by_group_oof"].items():
        s = d["summary"]; L.append(f"| {c} | {s['demographic_parity_difference']} | {s['disparate_impact_ratio']} | {s['equal_opportunity_difference']} | {s['fpr_difference']} |")
    L += ["", "## Group detail", ""]
    for c, d in r["by_group_oof"].items():
        L += [f"### {c}", "", "| Group | n | Historical approval | Model approval | TPR | FPR | Precision | Accuracy |", "|---|---:|---:|---:|---:|---:|---:|---:|"]
        for g, v in d["groups"].items():
            flag = "" if v["sufficient_sample"] else " ⚠ small"
            L.append(f"| {g}{flag} | {v['n']} | {v['actual_approval_rate']:.1%} | {v['predicted_approval_rate']:.1%} | {v['tpr']} | {v['fpr']} | {v['precision']} | {v['accuracy']} |")
        L.append("")
    a = r["ablation_with_sensitive_features"]
    L += ["## Ablation: what if Gender and Marital_Status were model inputs?", "",
          f"* Gender demographic-parity difference — without sensitive features: {r['by_group_oof']['Gender']['summary']['demographic_parity_difference']}, with: {a['Gender']['demographic_parity_difference']}",
          f"* Marital_Status demographic-parity difference — without: {r['by_group_oof']['Marital_Status']['summary']['demographic_parity_difference']}, with: {a['Marital_Status']['demographic_parity_difference']}",
          "* Removing the attributes changes little: the group gap in historical labels is still reflected in predictions through other features and label patterns.", "",
          "## Proxy check", f"* Predicting Gender from the model's inputs: 5-fold ROC-AUC = **{r['proxy_check']['cv_roc_auc']}**. {r['proxy_check']['interpretation']}", "",
          "## Notes and limitations", *[f"* {n}" for n in r["notes"]], "",
          "Figure: `figures/fairness_selection_rates.png`."]
    (config.REPORT_DIR / "fairness_report.md").write_text("\n".join(L))


if __name__ == "__main__":
    main()
