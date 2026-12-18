"""The deployable model object: fitted pipeline + optional probability calibrator + decision
threshold + explanation support. One joblib file contains everything the web app needs."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

import numpy as np
import pandas as pd
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import Pipeline

from . import config
from .features import original_feature_of

_EPS = 1e-6


def _logit(p):
    p = np.clip(np.asarray(p, dtype=float), _EPS, 1 - _EPS)
    return np.log(p / (1 - p))


class PlattCalibrator:
    """1-D logistic (Platt) calibration fitted on held-out validation scores."""

    def __init__(self):
        self.lr = LogisticRegression(C=1e6)

    def fit(self, raw_proba, y):
        self.lr.fit(_logit(raw_proba).reshape(-1, 1), y)
        return self

    def transform(self, raw_proba):
        return self.lr.predict_proba(_logit(raw_proba).reshape(-1, 1))[:, 1]


@dataclass
class CreditWiseModel:
    pipeline: Pipeline
    threshold: float
    model_name: str
    version: str = config.MODEL_VERSION
    calibrator: PlattCalibrator | None = None
    background: pd.DataFrame | None = None  # raw training sample for SHAP
    input_columns: list = field(default_factory=lambda: config.NUMERIC_FEATURES + config.CATEGORICAL_FEATURES)
    _explainer: Any = field(default=None, repr=False, compare=False)

    # ---------- prediction ----------
    def _frame(self, X) -> pd.DataFrame:
        if isinstance(X, dict):
            X = [X]
        df = pd.DataFrame(X).copy()
        for c in self.input_columns:
            if c not in df.columns:
                df[c] = np.nan
        for c in config.NUMERIC_FEATURES:
            df[c] = pd.to_numeric(df[c], errors="coerce")
        for c in config.CATEGORICAL_FEATURES:
            df[c] = df[c].astype(object).where(df[c].notna(), np.nan)
        return df[self.input_columns]

    def raw_proba(self, X) -> np.ndarray:
        return self.pipeline.predict_proba(self._frame(X))[:, 1]

    def predict_proba(self, X) -> np.ndarray:
        p = self.raw_proba(X)
        return self.calibrator.transform(p) if self.calibrator is not None else p

    def predict(self, X) -> np.ndarray:
        return (self.predict_proba(X) >= self.threshold).astype(int)

    # ---------- explanation ----------
    def _transformed(self, X):
        pre = Pipeline(self.pipeline.steps[:-1])
        return pre.transform(self._frame(X)), list(self.pipeline.named_steps["preprocess"].get_feature_names_out())

    def explainer(self):
        if self._explainer is None:
            import shap
            est = self.pipeline.named_steps["model"]
            bg, _ = self._transformed(self.background)
            if isinstance(est, LogisticRegression):
                self._explainer = shap.LinearExplainer(est, bg)
            else:
                self._explainer = shap.TreeExplainer(est, bg, model_output="raw" if "XGB" in type(est).__name__ else "probability")
        return self._explainer

    def shap_values(self, X):
        """SHAP values per transformed feature (log-odds for linear/XGB, probability for sklearn trees)."""
        Xt, names = self._transformed(X)
        sv = self.explainer().shap_values(Xt)
        sv = np.asarray(sv)
        if sv.ndim == 3:  # (n, features, classes)
            sv = sv[..., 1]
        base = self.explainer().expected_value
        base = float(np.ravel(base)[-1])
        return sv, names, base

    def explain(self, record: dict, top_k: int = 6) -> dict:
        """Per-applicant explanation aggregated to original input features."""
        sv, names, base = self.shap_values(record)
        contrib: dict[str, float] = {}
        for name, v in zip(names, sv[0]):
            key = original_feature_of(name)
            contrib[key] = contrib.get(key, 0.0) + float(v)
        items = sorted(contrib.items(), key=lambda kv: -abs(kv[1]))
        from .features import FeatureEngineer
        shown = FeatureEngineer().transform(self._frame(record)).iloc[0].to_dict()
        return {
            "base_value": base,
            "output_space": "log-odds" if self.space == "log-odds" else "probability",
            "contributions": [{"feature": k, "value": round(v, 5)} for k, v in items],
            "summary": human_summary(items[:top_k], shown),
        }

    @property
    def space(self) -> str:
        est = self.pipeline.named_steps["model"]
        return "log-odds" if isinstance(est, LogisticRegression) or "XGB" in type(est).__name__ else "probability"


LABELS = {
    "Credit_Score": "credit score", "DTI_Ratio": "debt-to-income ratio", "Applicant_Income": "applicant income",
    "Coapplicant_Income": "co-applicant income", "Loan_Amount": "requested loan amount", "Loan_Term": "loan term",
    "Existing_Loans": "number of existing loans", "Savings": "savings", "Collateral_Value": "collateral value",
    "Age": "age", "Dependents": "number of dependents", "Total_Income": "combined monthly income",
    "Loan_To_Income": "loan-to-annual-income ratio", "Collateral_Coverage": "collateral coverage of the loan",
    "Savings_To_Loan": "savings relative to the loan", "Est_Monthly_Installment": "estimated monthly instalment",
    "Employment_Status": "employment status", "Loan_Purpose": "loan purpose", "Property_Area": "property area",
    "Education_Level": "education level", "Employer_Category": "employer category",
}


def feature_label(name: str) -> str:
    return LABELS.get(name, name.replace("_", " ").lower())


def _fmt(feature: str, record: dict):
    v = record.get(feature)
    if v is not None and v != "" and not (isinstance(v, float) and np.isnan(v)):
        if isinstance(v, (int, float, np.floating)) and feature in ("DTI_Ratio", "Loan_To_Income", "Collateral_Coverage", "Savings_To_Loan"):
            return f"{v:.2f}"
        if feature in ("Total_Income", "Est_Monthly_Installment"):
            return f"{v:,.0f}"
        if isinstance(v, (int, np.integer)) and not isinstance(v, bool):
            return f"{int(v):,}"
        if isinstance(v, (float, np.floating)) and float(v).is_integer():
            return f"{int(v):,}"
        if isinstance(v, (int, float, np.integer, np.floating)):
            return f"{float(v):,.2f}"
        return str(v)
    return None


def human_summary(items, record: dict) -> list[str]:
    out = []
    for feat, val in items:
        if abs(val) < 1e-4:
            continue
        direction = "towards approval" if val > 0 else "towards rejection"
        shown = _fmt(feat, record)
        if shown is None and feat in config.NUMERIC_FEATURES + config.CATEGORICAL_FEATURES:
            shown = "missing (imputed)"
        what = f"The {feature_label(feat)}" + (f" ({shown})" if shown else "")
        out.append(f"{what} moved the model's score {direction}.")
    return out
