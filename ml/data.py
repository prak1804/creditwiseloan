"""Data loading, cleaning and labelled/unlabelled separation.

The raw CSV is never modified. All cleaning happens in memory and every rule is documented
in reports/data_cleaning.md.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from . import config


def load_raw(path=config.RAW_DATA) -> pd.DataFrame:
    return pd.read_csv(path)


def normalise_categories(df: pd.DataFrame) -> pd.DataFrame:
    """Trim whitespace in categorical columns. Values are already consistent in the CSV
    (verified in the audit) so this is a defensive step for new inputs only."""
    out = df.copy()
    for col in config.CATEGORICAL_FEATURES + [config.TARGET]:
        if col in out.columns:
            s = out[col].astype(object)
            s = s.map(lambda v: v.strip() if isinstance(v, str) else v)
            out[col] = s.where(s.notna() & (s != ""), np.nan).astype(object)
    return out


def split_labelled(df: pd.DataFrame):
    """Return (labelled, unlabelled). Rows with a missing target are NOT treated as rejections;
    they are excluded from supervised training and kept aside."""
    df = normalise_categories(df)
    mask = df[config.TARGET].isin(config.TARGET_MAP.keys())
    labelled = df[mask].copy()
    labelled[config.TARGET] = labelled[config.TARGET].map(config.TARGET_MAP).astype(int)
    unlabelled = df[~mask].copy()
    return labelled, unlabelled


def features_and_target(labelled: pd.DataFrame):
    X = labelled[config.NUMERIC_FEATURES + config.CATEGORICAL_FEATURES].copy()
    y = labelled[config.TARGET].astype(int)
    return X, y
