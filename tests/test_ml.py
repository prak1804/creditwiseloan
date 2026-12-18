"""ML pipeline tests (pytest). Run: pytest tests/test_ml.py"""
import math

import numpy as np
import pandas as pd
import pytest

from ml import config
from ml.data import features_and_target, load_raw, split_labelled
from ml.features import FeatureEngineer, build_pipeline, original_feature_of
from ml.predict import load_metadata, load_model, predict

GOOD = {"Applicant_Income": 15000, "Coapplicant_Income": 3000, "Employment_Status": "Salaried", "Age": 35,
        "Marital_Status": "Married", "Dependents": 1, "Credit_Score": 780, "Existing_Loans": 0, "DTI_Ratio": 0.15,
        "Savings": 15000, "Collateral_Value": 40000, "Loan_Amount": 10000, "Loan_Term": 36, "Loan_Purpose": "Home",
        "Property_Area": "Urban", "Education_Level": "Graduate", "Gender": "Female", "Employer_Category": "Government"}
POOR = {**GOOD, "Credit_Score": 560, "DTI_Ratio": 0.58, "Applicant_Income": 2500, "Loan_Amount": 39000}


def test_raw_csv_is_unmodified_and_split_excludes_unlabelled():
    df = load_raw()
    assert df.shape == (1000, 20)
    lab, unlab = split_labelled(df)
    assert len(lab) == 950 and len(unlab) == 50
    assert set(lab[config.TARGET].unique()) == {0, 1}
    assert unlab[config.TARGET].isna().all()


def test_applicant_id_and_sensitive_features_not_used():
    model = load_model()
    names = list(model.pipeline.named_steps["preprocess"].get_feature_names_out())
    used = {original_feature_of(n) for n in names}
    assert "Applicant_ID" not in used
    assert not used & set(config.SENSITIVE_FEATURES)


def test_feature_engineering_handles_missing_and_zero():
    X = pd.DataFrame([{**GOOD, "Loan_Term": 0, "Applicant_Income": np.nan, "Coapplicant_Income": np.nan}])
    out = FeatureEngineer().transform(X)
    assert math.isnan(out["Est_Monthly_Installment"][0])
    assert math.isnan(out["Total_Income"][0])
    assert out["Collateral_Coverage"][0] == pytest.approx(4.0)


def test_pipeline_fits_on_small_sample():
    from sklearn.linear_model import LogisticRegression
    X, y = features_and_target(split_labelled(load_raw())[0])
    pipe = build_pipeline(LogisticRegression(max_iter=500)).fit(X.iloc[:200], y.iloc[:200])
    p = pipe.predict_proba(X.iloc[200:210])[:, 1]
    assert ((p >= 0) & (p <= 1)).all()


def test_model_loads_and_metadata_consistent():
    model, meta = load_model(), load_metadata()
    assert meta["model_version"] == model.version
    assert meta["model_name"] == model.model_name
    assert 0 < model.threshold < 1
    assert meta["metrics"]["test"]["roc_auc"] > 0.8


def test_prediction_output_and_ordering():
    good, poor = predict(GOOD), predict(POOR)
    for r in (good, poor):
        assert 0.0 <= r["score"] <= 1.0
        assert r["recommendation"] in {"APPROVE", "REJECT"}
        assert r["explanation"]["contributions"]
    assert good["recommendation"] == "APPROVE" and poor["recommendation"] == "REJECT"
    assert good["score"] > poor["score"]


def test_prediction_with_missing_values():
    rec = {k: v for k, v in GOOD.items() if k not in ("Savings", "Loan_Purpose")}
    r = predict(rec)
    assert 0 <= r["score"] <= 1
    assert set(r["missing_inputs"]) == {"Savings", "Loan_Purpose"}


def test_unknown_category_is_ignored_not_crashing():
    r = predict({**GOOD, "Loan_Purpose": "Yacht"}, explain=False)
    assert 0 <= r["score"] <= 1


def test_invalid_numeric_string_becomes_missing():
    r = predict({**GOOD, "Savings": "abc"}, explain=False)
    assert 0 <= r["score"] <= 1


def test_explanation_additivity_for_logodds_model():
    model = load_model()
    if model.space != "log-odds" or model.calibrator is not None:
        pytest.skip("additivity check only for uncalibrated log-odds models")
    e = model.explain(GOOD)
    total = e["base_value"] + sum(c["value"] for c in e["contributions"])
    p = 1 / (1 + math.exp(-total))
    assert p == pytest.approx(float(model.predict_proba(GOOD)[0]), abs=0.02)


def test_gender_does_not_change_score():
    a = load_model().predict_proba({**GOOD, "Gender": "Male"})[0]
    b = load_model().predict_proba({**GOOD, "Gender": "Female"})[0]
    assert a == pytest.approx(b)
