"""The deployable model object: fitted pipeline + optional probability calibrator + decision
threshold + explanation support. One joblib file contains everything the web app needs."""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
import pandas as pd
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import Pipeline

from . import config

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
    reference: dict = field(default_factory=dict)  # typical training values used for explanations
    input_columns: list = field(default_factory=lambda: config.NUMERIC_FEATURES + config.CATEGORICAL_FEATURES)

    # ---------- prediction ----------
    def _frame(self, X) -> pd.DataFrame:
        if isinstance(X, dict):
            X = [X]
        df = pd.DataFrame(X).copy()
        for c in self.input_columns:
            if c not in df.columns:
                df[c] = np.nan
        for c in config.NUMERIC_FEATURES:
            df[c] = pd.to_numeric(df[c], errors="coerce").astype(float)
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
    def explain(self, record: dict, top_k: int = 6) -> dict:
        """Local explanation by single-feature substitution (scikit-learn/NumPy only).

        For each model input, the applicant's value is replaced by a typical training value (median for
        numbers, most frequent category for categories) and the model is re-scored. The contribution is
        score(actual) - score(with typical value): positive values pushed the score towards approval.
        Engineered ratios are recomputed automatically, so their effect is attributed to the raw inputs.
        This describes model behaviour only; it is not causal.
        """
        frame = self._frame(record)
        base_score = float(self.predict_proba(frame)[0])
        feats = config.MODEL_NUMERIC + config.MODEL_CATEGORICAL
        variants = pd.concat([frame] * len(feats), ignore_index=True)
        for i, f in enumerate(feats):
            variants.at[i, f] = self.reference[f]
        scores = self.predict_proba(variants)
        contrib = {f: round(base_score - float(s), 5) for f, s in zip(feats, scores)}
        items = sorted(contrib.items(), key=lambda kv: -abs(kv[1]))
        return {
            "method": "single-feature substitution with typical training values",
            "output_space": "score",
            "score": round(base_score, 5),
            "reference_values": {f: self.reference[f] for f in feats},
            "contributions": [{"feature": k, "value": v} for k, v in items],
            "summary": human_summary(items[:top_k], frame.iloc[0].to_dict()),
        }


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
        if abs(val) < 0.005:
            continue
        direction = "towards approval" if val > 0 else "towards rejection"
        pts = abs(val) * 100  # percentage points of the 0-1 score
        shown = _fmt(feat, record)
        if shown is None and feat in config.NUMERIC_FEATURES + config.CATEGORICAL_FEATURES:
            shown = "missing (imputed)"
        what = f"The {feature_label(feat)}" + (f" ({shown})" if shown else "")
        out.append(f"{what} moved the model's score {direction} by about {pts:.1f} percentage points compared with a typical value.")
    return out
