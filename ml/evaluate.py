"""Evaluation helpers: metrics, threshold analysis, calibration, plots."""
from __future__ import annotations

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from sklearn.calibration import calibration_curve
from sklearn.metrics import (accuracy_score, average_precision_score, balanced_accuracy_score, brier_score_loss,
                             confusion_matrix, f1_score, precision_recall_curve, precision_score, recall_score,
                             roc_auc_score, roc_curve)


def classification_metrics(y, proba, threshold=0.5) -> dict:
    pred = (np.asarray(proba) >= threshold).astype(int)
    tn, fp, fn, tp = confusion_matrix(y, pred, labels=[0, 1]).ravel()
    return {
        "threshold": round(float(threshold), 4),
        "accuracy": round(accuracy_score(y, pred), 4),
        "balanced_accuracy": round(balanced_accuracy_score(y, pred), 4),
        "precision": round(precision_score(y, pred, zero_division=0), 4),
        "recall": round(recall_score(y, pred, zero_division=0), 4),
        "f1": round(f1_score(y, pred, zero_division=0), 4),
        "roc_auc": round(roc_auc_score(y, proba), 4),
        "pr_auc": round(average_precision_score(y, proba), 4),
        "brier": round(brier_score_loss(y, proba), 4),
        "confusion_matrix": {"tn": int(tn), "fp": int(fp), "fn": int(fn), "tp": int(tp)},
        "n": int(len(y)),
    }


def expected_calibration_error(y, proba, n_bins=10) -> float:
    y, proba = np.asarray(y), np.asarray(proba)
    bins = np.linspace(0, 1, n_bins + 1)
    idx = np.clip(np.digitize(proba, bins) - 1, 0, n_bins - 1)
    ece = 0.0
    for b in range(n_bins):
        m = idx == b
        if m.any():
            ece += m.mean() * abs(y[m].mean() - proba[m].mean())
    return round(float(ece), 4)


def best_f1_threshold(y, proba) -> float:
    grid = np.round(np.arange(0.10, 0.91, 0.01), 2)
    scores = [f1_score(y, (proba >= t).astype(int), zero_division=0) for t in grid]
    return float(grid[int(np.argmax(scores))])


def threshold_table(y, proba):
    rows = []
    for t in np.round(np.arange(0.1, 0.91, 0.05), 2):
        m = classification_metrics(y, proba, t)
        rows.append({k: m[k] for k in ["threshold", "precision", "recall", "f1", "accuracy"]})
    return rows


COL = {"main": "#2b4c7e", "alt": "#c2452d", "ok": "#1f7a5a"}


def plot_roc_pr(curves: dict, out_roc, out_pr):
    fig, ax = plt.subplots(figsize=(5, 4.2))
    for name, (y, p) in curves.items():
        fpr, tpr, _ = roc_curve(y, p); ax.plot(fpr, tpr, label=f"{name} (AUC {roc_auc_score(y, p):.3f})")
    ax.plot([0, 1], [0, 1], "--", c="#999", lw=1); ax.set_xlabel("False positive rate"); ax.set_ylabel("True positive rate")
    ax.set_title("ROC curves (validation set)"); ax.legend(fontsize=7); fig.tight_layout(); fig.savefig(out_roc, dpi=110); plt.close(fig)
    fig, ax = plt.subplots(figsize=(5, 4.2))
    for name, (y, p) in curves.items():
        pr, rc, _ = precision_recall_curve(y, p); ax.plot(rc, pr, label=f"{name} (AP {average_precision_score(y, p):.3f})")
    base = np.mean(next(iter(curves.values()))[0]); ax.axhline(base, ls="--", c="#999", lw=1)
    ax.set_xlabel("Recall"); ax.set_ylabel("Precision"); ax.set_title("Precision–recall (validation set)"); ax.legend(fontsize=7)
    fig.tight_layout(); fig.savefig(out_pr, dpi=110); plt.close(fig)


def plot_confusion(cm: dict, title, out):
    m = np.array([[cm["tn"], cm["fp"]], [cm["fn"], cm["tp"]]])
    fig, ax = plt.subplots(figsize=(3.8, 3.4)); ax.imshow(m, cmap="Blues")
    for i in range(2):
        for j in range(2):
            ax.text(j, i, m[i, j], ha="center", va="center", fontsize=13, color="white" if m[i, j] > m.max() / 2 else "black")
    ax.set_xticks([0, 1]); ax.set_xticklabels(["Pred. reject", "Pred. approve"]); ax.set_yticks([0, 1]); ax.set_yticklabels(["Actual reject", "Actual approve"])
    ax.set_title(title, fontsize=10); fig.tight_layout(); fig.savefig(out, dpi=110); plt.close(fig)


def plot_calibration(series: dict, out):
    fig, ax = plt.subplots(figsize=(5, 4.2)); ax.plot([0, 1], [0, 1], "--", c="#999", lw=1, label="perfect")
    for name, (y, p) in series.items():
        fr, mp = calibration_curve(y, p, n_bins=8, strategy="quantile"); ax.plot(mp, fr, "o-", label=name)
    ax.set_xlabel("Mean predicted score"); ax.set_ylabel("Observed approval rate"); ax.set_title("Reliability diagram"); ax.legend(fontsize=7)
    fig.tight_layout(); fig.savefig(out, dpi=110); plt.close(fig)


def plot_threshold(y, p, chosen, out):
    ts = np.arange(0.05, 0.96, 0.01)
    P = [precision_score(y, p >= t, zero_division=0) for t in ts]; R = [recall_score(y, p >= t) for t in ts]; F = [f1_score(y, p >= t) for t in ts]
    fig, ax = plt.subplots(figsize=(5.5, 3.6)); ax.plot(ts, P, label="precision"); ax.plot(ts, R, label="recall"); ax.plot(ts, F, label="F1")
    ax.axvline(chosen, ls="--", c="#555", lw=1); ax.text(chosen + .01, .05, f"chosen {chosen:.2f}", fontsize=8)
    ax.set_xlabel("Decision threshold"); ax.set_title("Threshold analysis (validation set)"); ax.legend(fontsize=8)
    fig.tight_layout(); fig.savefig(out, dpi=110); plt.close(fig)
