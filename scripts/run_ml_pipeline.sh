#!/usr/bin/env bash
# Reproduce every ML artefact from the raw CSV: audit → train/evaluate/save → SHAP → fairness → notebook.
set -euo pipefail
cd "$(dirname "$0")/.."
python -m ml.audit
python -m ml.train
python -m ml.explain
python -m ml.fairness
python scripts/build_eda_notebook.py
jupyter nbconvert --to notebook --execute --inplace notebooks/01_eda.ipynb
