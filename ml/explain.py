"""Phase 3a: explainability with scikit-learn only.

* Global: permutation importance (drop in test-set ROC-AUC when one input is shuffled), computed on the
  raw input columns so each bar is a field on the application form.
* Local: single-feature substitution (see CreditWiseModel.explain).

Both describe how the *model* uses inputs, learned from historical approval decisions. They are not
causal effects and not the reasons a lender must use.

Run:  python -m ml.explain      (figures need matplotlib from requirements-dev.txt)
"""
from __future__ import annotations

import json

import joblib
import numpy as np
from sklearn.inspection import permutation_importance
from sklearn.model_selection import train_test_split

from . import config
from .data import features_and_target, load_raw, split_labelled
from .model import feature_label

DISCLAIMER = ("Importance and contributions describe how this model's score responds to each input, based on patterns in "
              "historical approval decisions. They are not causal effects and are not the reasons a bank must use to approve or reject a loan.")


def test_split():
    labelled, _ = split_labelled(load_raw())
    X, y = features_and_target(labelled)
    _, X_test, _, y_test = train_test_split(X, y, test_size=0.20, stratify=y, random_state=config.RANDOM_STATE)
    return X_test, y_test


class _Scorer:
    """Adapter so permutation_importance scores the full CreditWiseModel (incl. any calibration)."""

    def __init__(self, model):
        self.model = model

    def fit(self, X, y):  # pragma: no cover - required by sklearn API, never called
        return self

    def predict_proba(self, X):
        p = self.model.predict_proba(X)
        return np.column_stack([1 - p, p])


def _roc_auc(est, X, y):
    from sklearn.metrics import roc_auc_score
    return roc_auc_score(y, est.predict_proba(X)[:, 1])


def main():
    model = joblib.load(config.MODEL_FILE)
    X_test, y_test = test_split()
    cols = config.MODEL_NUMERIC + config.MODEL_CATEGORICAL
    Xm = X_test[cols].reset_index(drop=True)

    class _Wrapped(_Scorer):
        def predict_proba(self, X):
            full = X.copy()
            for c in config.SENSITIVE_FEATURES:
                full[c] = np.nan
            return super().predict_proba(full)

    pi = permutation_importance(_Wrapped(model), Xm, y_test.values, scoring=_roc_auc, n_repeats=20, random_state=config.RANDOM_STATE)
    order = np.argsort(-pi.importances_mean)
    importance = [{"feature": cols[i], "label": feature_label(cols[i]), "importance": round(float(pi.importances_mean[i]), 5),
                   "std": round(float(pi.importances_std[i]), 5)} for i in order]

    examples = {}
    preds = model.predict(X_test)
    for label, val in [("approved", 1), ("rejected", 0)]:
        idx = int(np.where(preds == val)[0][0])
        rec = X_test.iloc[idx].to_dict()
        examples[label] = {"score": float(model.predict_proba(rec)[0]), "explanation": model.explain(rec)}

    out = {"model_version": model.version, "model_name": model.model_name, "method": "permutation importance (ROC-AUC drop, 20 repeats)",
           "evaluated_on": f"test split ({len(X_test)} rows)", "global_importance": importance, "examples": examples, "disclaimer": DISCLAIMER}
    (config.ARTIFACT_DIR / "explainability.json").write_text(json.dumps(out, indent=2, default=float))
    try:
        _plots(importance, examples)
    except ImportError:
        print("matplotlib not installed; skipping figures")
    for r in importance:
        print(f"{r['feature']:22s} {r['importance']:.4f} ± {r['std']:.4f}")


def _plots(importance, examples):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    F = config.FIGURE_DIR
    imp = importance[::-1]
    fig, ax = plt.subplots(figsize=(6.5, 5))
    ax.barh([r["label"] for r in imp], [r["importance"] for r in imp], xerr=[r["std"] for r in imp], color="#2b4c7e")
    ax.set_xlabel("drop in ROC-AUC when shuffled"); ax.set_title("Permutation importance (test set)")
    fig.tight_layout(); fig.savefig(F / "global_importance.png", dpi=110); plt.close(fig)
    for label, ex in examples.items():
        top = ex["explanation"]["contributions"][:8][::-1]
        fig, ax = plt.subplots(figsize=(6.5, 4))
        ax.barh([feature_label(t["feature"]) for t in top], [t["value"] for t in top], color=["#1f7a5a" if t["value"] > 0 else "#c2452d" for t in top])
        ax.axvline(0, c="#333", lw=.8); ax.set_xlabel("score change vs typical value")
        ax.set_title(f"Individual explanation — example {label} (score {ex['score']:.2f})")
        fig.tight_layout(); fig.savefig(F / f"individual_explanation_{label}.png", dpi=110); plt.close(fig)


if __name__ == "__main__":
    main()
