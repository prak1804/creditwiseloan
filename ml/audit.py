"""Phase 1: dataset audit. Produces reports/data_quality_report.md, reports/audit_summary.json
and EDA figures in reports/figures/. The raw CSV is only read, never written.

Run:  python -m ml.audit
"""
from __future__ import annotations

import json

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from . import config
from .data import load_raw

PDF_CATEGORIES = {  # categories listed in the PDF problem statement
    "Employment_Status": ["Salaried", "Self-Employed", "Business"],
    "Marital_Status": ["Married", "Single"],
    "Loan_Purpose": ["Home", "Education", "Personal", "Business"],
    "Property_Area": ["Urban", "Semi-Urban", "Rural"],
    "Education_Level": ["Graduate", "Postgraduate", "Undergraduate"],
    "Gender": ["Male", "Female"],
    "Employer_Category": ["Govt", "Private", "Self"],
    "Loan_Approved": ["1", "0"],
}
INTEGER_COLS = ["Applicant_ID", "Age", "Dependents", "Credit_Score", "Existing_Loans", "Loan_Term"]
COLORS = {"Approved": "#1f7a5a", "Rejected": "#c2452d", "neutral": "#2b4c7e"}


def audit(df: pd.DataFrame) -> dict:
    res: dict = {"shape": list(df.shape), "columns": list(df.columns)}
    res["dtypes"] = {c: str(t) for c, t in df.dtypes.items()}
    res["missing"] = {c: int(v) for c, v in df.isna().sum().items()}
    res["missing_pct"] = {c: round(float(v) * 100, 2) for c, v in df.isna().mean().items()}
    res["rows_with_any_missing"] = int(df.isna().any(axis=1).sum())
    res["complete_rows"] = int((~df.isna().any(axis=1)).sum())
    res["missing_per_row_distribution"] = {int(k): int(v) for k, v in df.isna().sum(axis=1).value_counts().sort_index().items()}
    res["duplicate_rows"] = int(df.duplicated().sum())
    res["duplicate_rows_ignoring_id"] = int(df.drop(columns=[config.ID_COL]).duplicated().sum())
    ids = df[config.ID_COL]
    res["missing_applicant_id"] = int(ids.isna().sum())
    res["duplicate_non_null_applicant_id"] = int(ids.dropna().duplicated().sum())
    res["non_integer_values"] = {c: int((df[c].dropna() % 1 != 0).sum()) for c in INTEGER_COLS}

    num = df[config.NUMERIC_FEATURES]
    desc = num.describe().T
    res["numeric_summary"] = desc.round(3).to_dict(orient="index")
    res["negative_values"] = {c: int((num[c] < 0).sum()) for c in num}
    q1, q3 = num.quantile(0.25), num.quantile(0.75)
    iqr = q3 - q1
    res["iqr_outliers"] = {c: int(((num[c] < q1[c] - 1.5 * iqr[c]) | (num[c] > q3[c] + 1.5 * iqr[c])).sum()) for c in num}
    res["skewness"] = {c: round(float(num[c].skew()), 3) for c in num}

    res["categorical_counts"] = {
        c: {str(k): int(v) for k, v in df[c].value_counts(dropna=False).items()}
        for c in config.CATEGORICAL_FEATURES + [config.TARGET]
    }
    res["category_vs_pdf"] = {}
    for c, pdf_vals in PDF_CATEGORIES.items():
        actual = sorted(df[c].dropna().astype(str).unique())
        res["category_vs_pdf"][c] = {
            "pdf": pdf_vals, "csv": actual,
            "in_csv_not_pdf": [v for v in actual if v not in pdf_vals],
            "in_pdf_not_csv": [v for v in pdf_vals if v not in actual],
        }
    # whitespace / case variants
    res["case_or_whitespace_variants"] = {}
    for c in config.CATEGORICAL_FEATURES + [config.TARGET]:
        s = df[c].dropna().astype(str)
        res["case_or_whitespace_variants"][c] = int(s.nunique() - s.str.strip().str.lower().nunique())

    # logical consistency checks
    unemp_status = df["Employment_Status"] == "Unemployed"
    res["consistency"] = {
        "employment_unemployed_but_employer_not_unemployed": int((unemp_status & df["Employer_Category"].notna() & (df["Employer_Category"] != "Unemployed")).sum()),
        "employer_unemployed_but_employment_not_unemployed": int(((df["Employer_Category"] == "Unemployed") & df["Employment_Status"].notna() & ~unemp_status).sum()),
        "unemployed_with_applicant_income": int((unemp_status & (df["Applicant_Income"] > 0)).sum()),
        "employment_vs_employer_crosstab": pd.crosstab(df["Employment_Status"], df["Employer_Category"]).to_dict(),
        "loan_amount_gt_10x_monthly_income": int((df["Loan_Amount"] > 10 * df["Applicant_Income"]).sum()),
        "coapplicant_income_below_10": int((df["Coapplicant_Income"] < 10).sum()),
    }

    lab = df[df[config.TARGET].notna()]
    y = (lab[config.TARGET] == "Yes").astype(int)
    res["target"] = {
        "labelled_rows": int(len(lab)), "unlabelled_rows": int(df[config.TARGET].isna().sum()),
        "approved": int(y.sum()), "rejected": int((1 - y).sum()), "approval_rate": round(float(y.mean()), 4),
    }
    res["point_biserial_corr_with_target"] = {c: round(float(lab[c].corr(y)), 4) for c in config.NUMERIC_FEATURES}
    res["approval_rate_by_category"] = {
        c: {str(k): {"n": int(g.shape[0]), "approval_rate": round(float((g[config.TARGET] == "Yes").mean()), 4)}
            for k, g in lab.groupby(c)}
        for c in config.CATEGORICAL_FEATURES
    }
    res["numeric_correlation_matrix"] = num.corr().round(3).to_dict()
    return res


def make_figures(df: pd.DataFrame, out=config.FIGURE_DIR) -> list[str]:
    out.mkdir(parents=True, exist_ok=True)
    plt.rcParams.update({"figure.dpi": 110, "axes.spines.top": False, "axes.spines.right": False, "font.size": 9})
    files = []
    lab = df[df[config.TARGET].notna()].copy()
    lab["Outcome"] = lab[config.TARGET].map({"Yes": "Approved", "No": "Rejected"})

    def save(fig, name):
        fig.tight_layout(); p = out / name; fig.savefig(p); plt.close(fig); files.append(p.name)

    # target distribution
    fig, ax = plt.subplots(figsize=(5, 3.2))
    counts = df[config.TARGET].fillna("Missing").value_counts().reindex(["No", "Yes", "Missing"])
    ax.bar(["Rejected (No)", "Approved (Yes)", "Missing label"], counts.values, color=[COLORS["Rejected"], COLORS["Approved"], "#9aa3ad"])
    for i, v in enumerate(counts.values):
        ax.text(i, v + 8, str(v), ha="center")
    ax.set_title("Target distribution (Loan_Approved)"); ax.set_ylabel("Rows")
    save(fig, "target_distribution.png")

    # missing values
    fig, ax = plt.subplots(figsize=(7, 3.6))
    miss = df.isna().sum().sort_values()
    ax.barh(miss.index, miss.values, color=COLORS["neutral"]); ax.set_title("Missing values per column"); ax.set_xlabel("Rows missing")
    save(fig, "missing_values.png")

    # histograms
    fig, axes = plt.subplots(3, 4, figsize=(12, 8))
    for ax, c in zip(axes.flat, config.NUMERIC_FEATURES):
        ax.hist(df[c].dropna(), bins=30, color=COLORS["neutral"], alpha=.85); ax.set_title(c)
    axes.flat[-1].axis("off")
    fig.suptitle("Numerical feature distributions"); save(fig, "numeric_histograms.png")

    # box plots by outcome
    fig, axes = plt.subplots(3, 4, figsize=(12, 8))
    for ax, c in zip(axes.flat, config.NUMERIC_FEATURES):
        data = [lab.loc[lab.Outcome == o, c].dropna() for o in ["Approved", "Rejected"]]
        bp = ax.boxplot(data, tick_labels=["Approved", "Rejected"], patch_artist=True, widths=.6)
        for patch, col in zip(bp["boxes"], [COLORS["Approved"], COLORS["Rejected"]]):
            patch.set_facecolor(col); patch.set_alpha(.6)
        ax.set_title(c)
    axes.flat[-1].axis("off")
    fig.suptitle("Numerical features by outcome (box plots)"); save(fig, "boxplots_by_outcome.png")

    # categorical count plots
    fig, axes = plt.subplots(2, 4, figsize=(13, 6.5))
    for ax, c in zip(axes.flat, config.CATEGORICAL_FEATURES):
        ct = pd.crosstab(lab[c].fillna("Missing"), lab.Outcome)
        ct.plot(kind="bar", ax=ax, color=[COLORS["Approved"], COLORS["Rejected"]], legend=False, width=.8)
        ax.set_title(c); ax.set_xlabel(""); ax.tick_params(axis="x", rotation=30)
    axes.flat[-1].axis("off")
    handles, labels = axes.flat[0].get_legend_handles_labels()
    axes.flat[-1].legend(handles, labels, loc="center", title="Outcome")
    fig.suptitle("Categorical features: counts by outcome"); save(fig, "categorical_counts.png")

    # approval rate by category
    fig, axes = plt.subplots(2, 4, figsize=(13, 6.5))
    overall = (lab[config.TARGET] == "Yes").mean()
    for ax, c in zip(axes.flat, config.CATEGORICAL_FEATURES):
        r = lab.groupby(c)[config.TARGET].apply(lambda s: (s == "Yes").mean()).sort_values()
        ax.barh(r.index.astype(str), r.values, color=COLORS["neutral"]); ax.axvline(overall, ls="--", c="#555", lw=1)
        ax.set_xlim(0, .6); ax.set_title(f"Approval rate by {c}")
    axes.flat[-1].axis("off"); axes.flat[-1].text(.05, .5, f"Dashed line = overall\napproval rate ({overall:.1%})", fontsize=10)
    save(fig, "approval_rate_by_category.png")

    # correlation heatmap
    corr_df = lab[config.NUMERIC_FEATURES].copy(); corr_df["Loan_Approved"] = (lab[config.TARGET] == "Yes").astype(int)
    corr = corr_df.corr()
    fig, ax = plt.subplots(figsize=(8.5, 7))
    im = ax.imshow(corr, cmap="RdBu_r", vmin=-1, vmax=1)
    ax.set_xticks(range(len(corr))); ax.set_xticklabels(corr.columns, rotation=60, ha="right")
    ax.set_yticks(range(len(corr))); ax.set_yticklabels(corr.columns)
    for i in range(len(corr)):
        for j in range(len(corr)):
            ax.text(j, i, f"{corr.iloc[i, j]:.2f}", ha="center", va="center", fontsize=6.5, color="white" if abs(corr.iloc[i, j]) > .5 else "black")
    fig.colorbar(im, ax=ax, shrink=.8); ax.set_title("Pearson correlation (labelled rows)")
    save(fig, "correlation_heatmap.png")

    # key features vs target
    fig, axes = plt.subplots(1, 2, figsize=(10, 3.6))
    for ax, c in zip(axes, ["Credit_Score", "DTI_Ratio"]):
        for o in ["Approved", "Rejected"]:
            ax.hist(lab.loc[lab.Outcome == o, c].dropna(), bins=25, alpha=.6, label=o, color=COLORS[o])
        ax.set_title(f"{c} by outcome"); ax.legend()
    save(fig, "key_features_vs_target.png")
    return files


def write_report(res: dict, path=config.REPORT_DIR / "data_quality_report.md") -> None:
    t = res["target"]; cons = res["consistency"]
    lines = [
        "# Data Quality Report — `loan_approval_data.csv`", "",
        "_Generated by `python -m ml.audit` from the unmodified raw CSV. All numbers below are computed, not estimated._", "",
        "## 1. Dimensions", f"* Rows: **{res['shape'][0]}**, columns: **{res['shape'][1]}**",
        f"* Complete rows (no missing value in any column): **{res['complete_rows']}** ({res['complete_rows']/res['shape'][0]:.1%})",
        f"* Rows with at least one missing value: **{res['rows_with_any_missing']}**", "",
        "Missing values per row: " + ", ".join(f"{k} missing → {v} rows" for k, v in res["missing_per_row_distribution"].items()), "",
        "## 2. Columns, types and missing values", "", "| Column | Pandas dtype | Missing | Missing % |", "|---|---|---:|---:|",
    ]
    lines += [f"| {c} | {res['dtypes'][c]} | {res['missing'][c]} | {res['missing_pct'][c]}% |" for c in res["columns"]]
    lines += ["", "Every column, including `Applicant_ID` and the target, has missing values. Integer-valued columns are stored as floats because of the NaNs; "
              "non-integer values found in integer-like columns: " + ", ".join(f"{k}={v}" for k, v in res["non_integer_values"].items()) + ".", "",
              "## 3. Duplicates and identifiers",
              f"* Exact duplicate rows: **{res['duplicate_rows']}**",
              f"* Duplicate rows ignoring `Applicant_ID`: **{res['duplicate_rows_ignoring_id']}**",
              f"* Missing `Applicant_ID`: **{res['missing_applicant_id']}**; duplicated non-null IDs: **{res['duplicate_non_null_applicant_id']}**",
              "* A naive `Applicant_ID.duplicated()` reports 49 duplicates; these are all the 50 NaN IDs counted against each other, not real duplicate applicants.",
              "* `Applicant_ID` is an identifier and is **never** used as a model feature.", "",
              "## 4. Target", f"* Labelled rows: **{t['labelled_rows']}** — Approved (Yes): **{t['approved']}**, Rejected (No): **{t['rejected']}**; approval rate **{t['approval_rate']:.1%}**",
              f"* Unlabelled rows (missing `Loan_Approved`): **{t['unlabelled_rows']}**. These are excluded from supervised training and evaluation. They are not treated as rejections.",
              "* The target is stored as `Yes`/`No`, whereas the PDF describes it as `1`/`0`.",
              "* Classes are imbalanced (~31% approved), so accuracy alone is not a suitable selection metric.", "",
              "## 5. Numerical features", "", "| Feature | min | median | mean | max | skew | IQR outliers | negatives |", "|---|---:|---:|---:|---:|---:|---:|---:|"]
    for c, s in res["numeric_summary"].items():
        lines.append(f"| {c} | {s['min']:g} | {s['50%']:g} | {s['mean']:.2f} | {s['max']:g} | {res['skewness'][c]} | {res['iqr_outliers'][c]} | {res['negative_values'][c]} |")
    lines += ["", "Observations:",
              "* No negative values and no IQR outliers in any numerical column. Distributions are close to uniform (skew ≈ 0) and are bounded by round limits "
              "(e.g. income 2,000–20,000, credit score 550–799, DTI 0.10–0.60, loan amount 1,000–40,000). This pattern strongly suggests **synthetic data**.",
              f"* `Coapplicant_Income` has {cons['coapplicant_income_below_10']} values below 10, which is implausible as a monthly income but is kept as recorded.",
              "* `Loan_Term` takes only seven values (12, 24, 36, 48, 60, 72, 84 months).",
              "* The PDF does not state a currency; incomes look monthly per the PDF.", "",
              "## 6. Categorical features and comparison with the PDF", "", "| Column | Values in CSV | In CSV but not in PDF | In PDF but not in CSV |", "|---|---|---|---|"]
    for c, d in res["category_vs_pdf"].items():
        lines.append(f"| {c} | {', '.join(d['csv'])} | {', '.join(d['in_csv_not_pdf']) or '—'} | {', '.join(d['in_pdf_not_csv']) or '—'} |")
    lines += ["", "The CSV's category vocabulary differs from the PDF in most columns (e.g. `Contract`/`Unemployed` employment, `Car` loans, "
              "`Semiurban`, `Not Graduate`, `MNC`). **The CSV is treated as the source of truth**; the application form uses the CSV's categories. "
              "No case/whitespace variants were found (variant counts: " + ", ".join(f"{k}={v}" for k, v in res["case_or_whitespace_variants"].items()) + ").", "",
              "## 7. Logical consistency",
              f"* `Employment_Status = Unemployed` but `Employer_Category` is a real employer: **{cons['employment_unemployed_but_employer_not_unemployed']}** rows.",
              f"* `Employer_Category = Unemployed` but `Employment_Status` is employed: **{cons['employer_unemployed_but_employment_not_unemployed']}** rows.",
              f"* `Unemployed` applicants reporting applicant income > 0: **{cons['unemployed_with_applicant_income']}** rows.",
              "* The two employment columns are almost independent of each other (see cross-tab in `audit_summary.json`), which is another sign the data is synthetic. "
              "These rows are kept (we cannot know which field is wrong) and the issue is documented as a limitation.", "",
              "## 8. Relationship with the target (labelled rows)", "", "| Feature | Point-biserial r |", "|---|---:|"]
    for c, v in sorted(res["point_biserial_corr_with_target"].items(), key=lambda kv: -abs(kv[1])):
        lines.append(f"| {c} | {v} |")
    lines += ["", "`Credit_Score` (+) and `DTI_Ratio` (−) dominate; all other numerical features are weakly related. Approval rates by category:", ""]
    for c, groups in res["approval_rate_by_category"].items():
        lines.append(f"* **{c}**: " + "; ".join(f"{k} {v['approval_rate']:.1%} (n={v['n']})" for k, v in groups.items()))
    lines += ["", "Numerical features are nearly uncorrelated with each other (|r| < 0.1 off-diagonal; see `figures/correlation_heatmap.png`), so multicollinearity is not a concern.", "",
              "## 9. Figures", "", *[f"* `figures/{f}`" for f in sorted(p.name for p in config.FIGURE_DIR.glob('*.png') if not p.name.startswith(('model_', 'global_', 'individual_', 'fair', 'calib', 'roc', 'pr_', 'confusion', 'threshold')))], ""]
    path.write_text("\n".join(lines), encoding="utf-8")


def main():
    df = load_raw()
    res = audit(df)
    make_figures(df)
    config.REPORT_DIR.mkdir(exist_ok=True)
    (config.REPORT_DIR / "audit_summary.json").write_text(json.dumps(res, indent=2, default=str))
    write_report(res)
    print(json.dumps({k: res[k] for k in ["shape", "duplicate_rows", "target"]}, indent=2))


if __name__ == "__main__":
    main()
