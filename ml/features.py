"""Feature engineering and preprocessing (Scikit-learn transformers).

All transformations are fitted inside the Pipeline on training data only, which prevents
leakage from the validation/test sets.
"""
from __future__ import annotations

import numpy as np
import pandas as pd
from sklearn.base import BaseEstimator, TransformerMixin
from sklearn.compose import ColumnTransformer
from sklearn.impute import SimpleImputer
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler

from . import config


class FeatureEngineer(BaseEstimator, TransformerMixin):
    """Adds affordability ratios that a loan officer would reason with.

    * Total_Income            = applicant + co-applicant monthly income
    * Loan_To_Income          = loan amount / annualised total income
    * Collateral_Coverage     = collateral value / loan amount
    * Savings_To_Loan         = savings / loan amount
    * Est_Monthly_Installment = loan amount / term (interest-free proxy; no rate is in the data)

    Missing inputs propagate as NaN and are imputed downstream. Stateless, so no leakage.
    """

    def fit(self, X, y=None):
        return self

    def transform(self, X):
        X = pd.DataFrame(X).copy()
        income = X["Applicant_Income"].fillna(0) + X["Coapplicant_Income"].fillna(0)
        income = income.where(~(X["Applicant_Income"].isna() & X["Coapplicant_Income"].isna()))
        loan = X["Loan_Amount"].replace(0, np.nan)
        X["Total_Income"] = income
        X["Loan_To_Income"] = X["Loan_Amount"] / (income * 12).replace(0, np.nan)
        X["Collateral_Coverage"] = X["Collateral_Value"] / loan
        X["Savings_To_Loan"] = X["Savings"] / loan
        X["Est_Monthly_Installment"] = X["Loan_Amount"] / X["Loan_Term"].replace(0, np.nan)
        return X

    def get_feature_names_out(self, input_features=None):
        base = list(input_features) if input_features is not None else []
        return np.array(base + config.ENGINEERED_FEATURES, dtype=object)


def build_preprocessor(scale: bool = True) -> ColumnTransformer:
    numeric_cols = config.MODEL_NUMERIC + config.ENGINEERED_FEATURES
    num_steps = [("impute", SimpleImputer(strategy="median"))]
    if scale:
        num_steps.append(("scale", StandardScaler()))
    cat_pipe = Pipeline([
        ("impute", SimpleImputer(strategy="constant", fill_value="Missing")),
        ("onehot", OneHotEncoder(handle_unknown="ignore", sparse_output=False)),
    ])
    return ColumnTransformer(
        [("num", Pipeline(num_steps), numeric_cols), ("cat", cat_pipe, config.MODEL_CATEGORICAL)],
        remainder="drop",  # drops Gender, Marital_Status and anything else not listed
        verbose_feature_names_out=True,
    )


def build_pipeline(estimator, scale: bool = True) -> Pipeline:
    return Pipeline([
        ("engineer", FeatureEngineer()),
        ("preprocess", build_preprocessor(scale=scale)),
        ("model", estimator),
    ])


def original_feature_of(transformed_name: str) -> str:
    """Map 'num__Credit_Score' / 'cat__Loan_Purpose_Home' back to the original column name."""
    name = transformed_name.split("__", 1)[-1]
    for col in config.MODEL_CATEGORICAL:
        if name.startswith(col + "_"):
            return col
    return name
