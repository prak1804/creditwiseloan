"""ML pipeline tests (Django SimpleTestCase: no database needed).  python manage.py test tests.test_ml"""
import math

import numpy as np
import pandas as pd
from django.test import SimpleTestCase
from sklearn.linear_model import LogisticRegression

from ml import config
from ml.data import features_and_target, load_raw, split_labelled
from ml.features import FeatureEngineer, build_pipeline, original_feature_of
from ml.predict import load_metadata, load_model, predict

GOOD = {"Applicant_Income": 15000, "Coapplicant_Income": 3000, "Employment_Status": "Salaried", "Age": 35,
        "Marital_Status": "Married", "Dependents": 1, "Credit_Score": 780, "Existing_Loans": 0, "DTI_Ratio": 0.15,
        "Savings": 15000, "Collateral_Value": 40000, "Loan_Amount": 10000, "Loan_Term": 36, "Loan_Purpose": "Home",
        "Property_Area": "Urban", "Education_Level": "Graduate", "Gender": "Female", "Employer_Category": "Government"}
POOR = {**GOOD, "Credit_Score": 560, "DTI_Ratio": 0.58, "Applicant_Income": 2500, "Loan_Amount": 39000}
# Borderline: only the credit score keeps this applicant below the threshold.
BORDERLINE = {**GOOD, "Credit_Score": 640, "DTI_Ratio": 0.25, "Applicant_Income": 9000}


class DataTests(SimpleTestCase):
    def test_raw_csv_shape_and_label_split(self):
        df = load_raw()
        self.assertEqual(df.shape, (1000, 20))
        lab, unlab = split_labelled(df)
        self.assertEqual((len(lab), len(unlab)), (950, 50))
        self.assertEqual(set(lab[config.TARGET].unique()), {0, 1})
        self.assertTrue(unlab[config.TARGET].isna().all(), "unlabelled rows must not be treated as rejections")

    def test_category_whitespace_normalised(self):
        df = load_raw().head(3).copy()
        df.loc[0, "Gender"] = "  Female "
        df.loc[1, "Gender"] = ""
        lab, _ = split_labelled(df)
        out = pd.concat([lab, _])
        self.assertIn("Female", set(out["Gender"].dropna()))
        self.assertNotIn("", set(out["Gender"].dropna()))


class FeatureTests(SimpleTestCase):
    def test_feature_engineering_handles_missing_and_zero(self):
        X = pd.DataFrame([{**GOOD, "Loan_Term": 0, "Applicant_Income": np.nan, "Coapplicant_Income": np.nan}])
        out = FeatureEngineer().transform(X)
        self.assertTrue(math.isnan(out["Est_Monthly_Installment"][0]))
        self.assertTrue(math.isnan(out["Total_Income"][0]))
        self.assertAlmostEqual(out["Collateral_Coverage"][0], 4.0)

    def test_pipeline_fits_and_outputs_probabilities(self):
        X, y = features_and_target(split_labelled(load_raw())[0])
        pipe = build_pipeline(LogisticRegression(max_iter=500)).fit(X.iloc[:200], y.iloc[:200])
        p = pipe.predict_proba(X.iloc[200:210])[:, 1]
        self.assertTrue(((p >= 0) & (p <= 1)).all())

    def test_identifier_and_sensitive_features_not_used(self):
        names = load_model().pipeline.named_steps["preprocess"].get_feature_names_out()
        used = {original_feature_of(n) for n in names}
        self.assertNotIn("Applicant_ID", used)
        self.assertFalse(used & set(config.SENSITIVE_FEATURES))


class ModelArtifactTests(SimpleTestCase):
    def test_model_loads_and_metadata_consistent(self):
        model, meta = load_model(), load_metadata()
        self.assertEqual(meta["model_version"], model.version)
        self.assertEqual(meta["model_name"], model.model_name)
        self.assertTrue(0 < model.threshold < 1)
        self.assertGreater(meta["metrics"]["test"]["roc_auc"], 0.8)
        for k in ["precision", "recall", "f1", "roc_auc", "confusion_matrix"]:
            self.assertIn(k, meta["metrics"]["test"])

    def test_prediction_output_and_ordering(self):
        good, poor = predict(GOOD), predict(POOR)
        for r in (good, poor):
            self.assertTrue(0.0 <= r["score"] <= 1.0)
            self.assertIn(r["recommendation"], {"APPROVE", "REJECT"})
            self.assertTrue(r["explanation"]["contributions"])
        self.assertEqual((good["recommendation"], poor["recommendation"]), ("APPROVE", "REJECT"))
        self.assertGreater(good["score"], poor["score"])

    def test_prediction_with_missing_values(self):
        r = predict({k: v for k, v in GOOD.items() if k not in ("Savings", "Loan_Purpose")})
        self.assertTrue(0 <= r["score"] <= 1)
        self.assertEqual(set(r["missing_inputs"]), {"Savings", "Loan_Purpose"})

    def test_unknown_category_and_bad_number_do_not_crash(self):
        self.assertTrue(0 <= predict({**GOOD, "Loan_Purpose": "Yacht"}, explain=False)["score"] <= 1)
        self.assertTrue(0 <= predict({**GOOD, "Savings": "abc"}, explain=False)["score"] <= 1)

    def test_explanation_is_consistent_with_model(self):
        model = load_model()
        e = model.explain(BORDERLINE)
        top = e["contributions"][0]
        self.assertEqual(top["feature"], "Credit_Score")
        self.assertLess(top["value"], -0.2, "a low credit score should push the score towards rejection")
        replaced = {**BORDERLINE, top["feature"]: e["reference_values"][top["feature"]]}
        delta = e["score"] - float(model.predict_proba(replaced)[0])
        self.assertAlmostEqual(delta, top["value"], places=4)
        self.assertTrue(e["summary"])

    def test_gender_does_not_change_score(self):
        m = load_model()
        self.assertAlmostEqual(float(m.predict_proba({**GOOD, "Gender": "Male"})[0]), float(m.predict_proba({**GOOD, "Gender": "Female"})[0]))
