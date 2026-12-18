"""Model-serving layer. Loads the trained CreditWise pipeline once per process and exposes
prediction + explanation. Nothing here returns hardcoded results: if the model cannot be loaded,
callers get ModelUnavailable and the API answers 503."""
from __future__ import annotations

import json
import logging
import threading
import time
from functools import lru_cache
from pathlib import Path

import joblib
from django.conf import settings

log = logging.getLogger("creditwise.ml")
_lock = threading.Lock()
_model = None


class ModelUnavailable(RuntimeError):
    pass


def get_model():
    global _model
    if _model is None:
        with _lock:
            if _model is None:
                path = Path(settings.ML_MODEL_PATH)
                if not path.exists():
                    raise ModelUnavailable(f"Model artifact not found at {path}")
                t = time.perf_counter()
                try:
                    _model = joblib.load(path)
                except Exception as exc:  # corrupt file / version mismatch
                    log.exception("model load failed")
                    raise ModelUnavailable(f"Model could not be loaded: {exc.__class__.__name__}") from exc
                log.info("model loaded name=%s version=%s in %.0fms", _model.model_name, _model.version, (time.perf_counter() - t) * 1000)
    return _model


def _artifact(name: str) -> dict:
    p = Path(settings.ML_ARTIFACT_DIR) / name
    if not p.exists():
        return {}
    with open(p) as fh:
        return json.load(fh)


@lru_cache(maxsize=1)
def metadata() -> dict:
    return _artifact("model_metadata.json")


@lru_cache(maxsize=1)
def explainability() -> dict:
    return _artifact("explainability.json")


@lru_cache(maxsize=1)
def fairness() -> dict:
    return _artifact("fairness_report.json")


def model_info() -> dict:
    m = metadata()
    return {"name": m.get("model_name"), "version": m.get("model_version"), "trained": m.get("training_date"),
            "threshold": m.get("training_config", {}).get("decision_threshold"),
            "calibrated": m.get("training_config", {}).get("calibrated")}


def predict(features: dict) -> dict:
    model = get_model()
    t = time.perf_counter()
    score = float(model.predict_proba(features)[0])
    try:
        explanation = model.explain(features)
    except Exception:  # explanation is best-effort; the prediction itself is still valid
        log.exception("explanation failed")
        explanation = {"error": "Explanation unavailable for this prediction."}
    explanation["disclaimer"] = ("Contributions describe how the model's score responded to this application's inputs, "
                                 "learned from historical approval decisions. They are not causal and are not the reasons a lender must use.")
    latency = int((time.perf_counter() - t) * 1000)
    rec = "APPROVE" if score >= model.threshold else "REJECT"
    log.info("prediction rec=%s score=%.4f version=%s latency=%dms", rec, score, model.version, latency)
    return {"recommendation": rec, "score": score, "threshold": float(model.threshold), "model_name": model.model_name,
            "model_version": model.version, "explanation": explanation, "latency_ms": latency}
