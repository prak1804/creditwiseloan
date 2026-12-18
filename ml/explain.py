"""Phase 3a: global explainability with SHAP.

SHAP values describe how the *model* uses each input to produce its score (log-odds for XGBoost /
logistic regression). They are associations learned from historical decisions, not causal effects
and not the reasons a lender must use.

Run:  python -m ml.explain
"""
from __future__ import annotations

import json

import joblib
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from sklearn.model_selection import train_test_split

from . import config
from .data import features_and_target, load_raw, split_labelled
from .features import original_feature_of
from .model import feature_label


def test_split():
    labelled, _ = split_labelled(load_raw())
    X, y = features_and_target(labelled)
    _, X_test, _, y_test = train_test_split(X, y, test_size=0.20, stratify=y, random_state=config.RANDOM_STATE)
    return X_test, y_test


def aggregate(sv: np.ndarray, names: list[str]) -> pd.DataFrame:
    groups: dict[str, np.ndarray] = {}
    for i, n in enumerate(names):
        k = original_feature_of(n)
        groups[k] = groups.get(k, 0) + sv[:, i]
    return pd.DataFrame(groups)


def main():
    import shap
    model = joblib.load(config.MODEL_FILE)
    X_test, y_test = test_split()
    sv, names, base = model.shap_values(X_test)
    agg = aggregate(sv, names)
    importance = agg.abs().mean().sort_values(ascending=False)
    direction = {c: float(np.corrcoef(agg[c], model._transformed(X_test)[0][:, [original_feature_of(n) == c for n in names].index(True)])[0, 1])
                 for c in agg.columns if c in config.MODEL_NUMERIC + config.ENGINEERED_FEATURES and agg[c].std() > 0}

    F = config.FIGURE_DIR
    fig, ax = plt.subplots(figsize=(6.5, 5))
    imp = importance[::-1]
    ax.barh([feature_label(i) for i in imp.index], imp.values, color="#2b4c7e")
    ax.set_xlabel(f"mean |SHAP value| ({model.space})"); ax.set_title(f"Global feature importance — {model.model_name} (test set)")
    fig.tight_layout(); fig.savefig(F / "shap_global_importance.png", dpi=110); plt.close(fig)

    Xt, _ = model._transformed(X_test)
    plt.figure()
    shap.summary_plot(sv, Xt, feature_names=[n.split("__", 1)[-1] for n in names], show=False, max_display=15, plot_size=(8, 6))
    plt.title("SHAP summary (beeswarm), test set"); plt.tight_layout(); plt.savefig(F / "shap_beeswarm.png", dpi=110); plt.close("all")

    # one illustrative individual explanation (waterfall) for the first approved and first rejected test case
    examples = {}
    for label, idx in [("approved", int(np.where(model.predict(X_test) == 1)[0][0])), ("rejected", int(np.where(model.predict(X_test) == 0)[0][0]))]:
        rec = X_test.iloc[idx].to_dict()
        e = model.explain(rec)
        examples[label] = {"score": float(model.predict_proba(rec)[0]), "explanation": e}
        top = e["contributions"][:8][::-1]
        fig, ax = plt.subplots(figsize=(6.5, 4))
        ax.barh([feature_label(t["feature"]) for t in top], [t["value"] for t in top], color=["#1f7a5a" if t["value"] > 0 else "#c2452d" for t in top])
        ax.axvline(0, c="#333", lw=.8); ax.set_xlabel(f"contribution to model score ({model.space})")
        ax.set_title(f"Individual explanation — example {label} (score {examples[label]['score']:.2f})")
        fig.tight_layout(); fig.savefig(F / f"shap_individual_{label}.png", dpi=110); plt.close(fig)

    out = {
        "model_version": model.version, "model_name": model.model_name, "output_space": model.space, "base_value": base,
        "evaluated_on": f"test split ({len(X_test)} rows)",
        "global_importance": [{"feature": k, "label": feature_label(k), "mean_abs_shap": round(float(v), 5),
                               "direction_corr": (round(direction[k], 3) if k in direction else None)} for k, v in importance.items()],
        "examples": examples,
        "disclaimer": ("SHAP values describe how this model's score responds to each input, based on patterns in historical "
                       "approval decisions. They are not causal effects and are not the reasons a bank must use to approve or reject a loan."),
    }
    (config.ARTIFACT_DIR / "explainability.json").write_text(json.dumps(out, indent=2, default=float))
    print(importance.round(4).to_string())


if __name__ == "__main__":
    main()
