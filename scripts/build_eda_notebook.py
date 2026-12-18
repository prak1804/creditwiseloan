"""Builds notebooks/01_eda.ipynb (then execute with nbconvert). Keeping the notebook generated from
a script makes it reproducible and reviewable in diffs."""
import nbformat as nbf
from pathlib import Path

md, code = nbf.v4.new_markdown_cell, nbf.v4.new_code_cell
cells = [
    md("# CreditWise — Exploratory Data Analysis\n\nDataset: `data/raw/loan_approval_data.csv` (read-only). "
       "Problem statement: `docs/problem_statement.pdf`.\n\nThis notebook audits data quality, explores feature distributions and their relationship with the "
       "historical approval label, and records cleaning decisions. **The label is a historical approval decision, not repayment/default.**"),
    code("import sys, pathlib\nROOT = pathlib.Path.cwd().parent if pathlib.Path.cwd().name == 'notebooks' else pathlib.Path.cwd()\nsys.path.insert(0, str(ROOT))\n"
         "import pandas as pd, numpy as np, matplotlib.pyplot as plt\nfrom ml import config\nfrom ml.audit import audit, PDF_CATEGORIES\n"
         "pd.set_option('display.width', 160); pd.set_option('display.max_columns', 30)\n%matplotlib inline\n"
         "df = pd.read_csv(ROOT / 'data/raw/loan_approval_data.csv')\nres = audit(df)\ndf.head()"),
    md("## 1. Dimensions and types"),
    code("print('shape:', df.shape)\ndf.dtypes.to_frame('dtype').T"),
    md("## 2. Missing values\nEvery column — including the ID and the target — has exactly 50 missing values (5%). They are scattered: 649 rows have at least one gap."),
    code("pd.DataFrame({'missing': df.isna().sum(), 'pct': (df.isna().mean()*100).round(1)}).T"),
    code("df.isna().sum(axis=1).value_counts().sort_index().rename('rows').to_frame().T"),
    code("fig, ax = plt.subplots(figsize=(9, 3)); ax.imshow(df.isna().T, aspect='auto', cmap='Greys', interpolation='nearest')\n"
         "ax.set_yticks(range(df.shape[1])); ax.set_yticklabels(df.columns, fontsize=7); ax.set_xlabel('row'); ax.set_title('Missing-value map (black = missing)'); plt.show()"),
    md("## 3. Duplicates and identifiers"),
    code("print('exact duplicate rows:', df.duplicated().sum())\nprint('duplicates ignoring Applicant_ID:', df.drop(columns='Applicant_ID').duplicated().sum())\n"
         "print('naive Applicant_ID.duplicated():', df.Applicant_ID.duplicated().sum(), '<- these are NaN IDs')\nprint('duplicated non-null IDs:', df.Applicant_ID.dropna().duplicated().sum())"),
    md("## 4. Target distribution\nRows with a missing label are **not** rejections; they are excluded from supervised learning."),
    code("display(df.Loan_Approved.value_counts(dropna=False).rename('rows').to_frame().T)\nfrom IPython.display import Image\nImage(str(ROOT/'reports/figures/target_distribution.png'))"),
    md("## 5. Numerical features"),
    code("df[config.NUMERIC_FEATURES].describe().T.round(2)"),
    code("pd.DataFrame({'skew': res['skewness'], 'IQR outliers': res['iqr_outliers'], 'negatives': res['negative_values']}).T"),
    code("Image(str(ROOT/'reports/figures/numeric_histograms.png'))"),
    md("Distributions are close to uniform and bounded by round numbers — characteristic of synthetic data. No outliers by the 1.5×IQR rule, so no clipping is applied."),
    code("Image(str(ROOT/'reports/figures/boxplots_by_outcome.png'))"),
    md("## 6. Categorical features and the PDF vocabulary"),
    code("pd.DataFrame({c: {'CSV': ', '.join(v['csv']), 'only in CSV': ', '.join(v['in_csv_not_pdf']), 'only in PDF': ', '.join(v['in_pdf_not_csv'])} for c, v in res['category_vs_pdf'].items()}).T"),
    code("Image(str(ROOT/'reports/figures/categorical_counts.png'))"),
    md("## 7. Logical consistency\n`Employment_Status` and `Employer_Category` are nearly independent — e.g. *Unemployed* applicants with a *Government* employer."),
    code("pd.crosstab(df.Employment_Status, df.Employer_Category, margins=True)"),
    code("{k: v for k, v in res['consistency'].items() if k != 'employment_vs_employer_crosstab'}"),
    md("## 8. Correlations"),
    code("Image(str(ROOT/'reports/figures/correlation_heatmap.png'))"),
    code("pd.Series(res['point_biserial_corr_with_target']).sort_values(key=abs, ascending=False).to_frame('r with approval')"),
    md("## 9. Feature vs target"),
    code("Image(str(ROOT/'reports/figures/key_features_vs_target.png'))"),
    code("Image(str(ROOT/'reports/figures/approval_rate_by_category.png'))"),
    code("lab = df[df.Loan_Approved.notna()].assign(y=lambda d: (d.Loan_Approved=='Yes').astype(int))\n"
         "lab.groupby(pd.cut(lab.Credit_Score, [549, 600, 650, 700, 750, 800])).y.agg(['mean', 'size']).rename(columns={'mean': 'approval_rate'})"),
    code("lab.groupby(pd.cut(lab.DTI_Ratio, [0.09, .2, .3, .4, .5, .6])).y.agg(['mean', 'size']).rename(columns={'mean': 'approval_rate'})"),
    md("## 10. Key findings\n"
       "* 1,000 rows × 20 columns; 950 labelled (298 approved, 652 rejected → 31.4% approval). 50 unlabelled rows are set aside.\n"
       "* ~5% missing in every column; imputation (median / explicit `Missing` category) inside the model pipeline instead of dropping 68% of rows.\n"
       "* No duplicates, no out-of-range or negative values, no outliers. Near-uniform distributions suggest synthetic data.\n"
       "* The CSV's category vocabulary differs from the PDF; the CSV is used as the source of truth.\n"
       "* `Credit_Score` (r≈+0.49) and `DTI_Ratio` (r≈−0.47) carry most of the signal; other features are weak.\n"
       "* Employment columns contradict each other in ~17% of rows — a data-quality limitation.\n"
       "* Raw approval rates differ by Gender (Female 34.2% vs Male 28.8%) and other groups; this is examined in the fairness analysis.\n\n"
       "Full report: `reports/data_quality_report.md`; cleaning log: `reports/data_cleaning.md`."),
]
nb = nbf.v4.new_notebook(); nb.cells = cells
nb.metadata["kernelspec"] = {"name": "python3", "display_name": "Python 3", "language": "python"}
out = Path(__file__).resolve().parent.parent / "notebooks" / "01_eda.ipynb"
nbf.write(nb, out); print(out)
