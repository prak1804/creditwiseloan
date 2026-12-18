"""Prediction entry point (library + CLI).

    python -m ml.predict '{"Credit_Score": 720, "DTI_Ratio": 0.25, ...}'

Missing fields are allowed (the pipeline imputes them) and are reported back.
"""
from __future__ import annotations

import json
import sys
from functools import lru_cache

import joblib

from . import config


@lru_cache(maxsize=1)
def load_model(path: str = str(config.MODEL_FILE)):
    return joblib.load(path)


@lru_cache(maxsize=1)
def load_metadata(path: str = str(config.METADATA_FILE)) -> dict:
    with open(path) as fh:
        return json.load(fh)


def predict(record: dict, explain: bool = True) -> dict:
    model = load_model()
    score = float(model.predict_proba(record)[0])
    out = {
        "recommendation": "APPROVE" if score >= model.threshold else "REJECT",
        "score": round(score, 4),
        "threshold": model.threshold,
        "model_name": model.model_name,
        "model_version": model.version,
        "missing_inputs": [c for c in config.MODEL_NUMERIC + config.MODEL_CATEGORICAL if record.get(c) in (None, "")],
    }
    if explain:
        out["explanation"] = model.explain(record)
    return out


if __name__ == "__main__":
    print(json.dumps(predict(json.loads(sys.argv[1])), indent=2))
