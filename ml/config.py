"""Central configuration for the CreditWise ML pipeline."""
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RAW_DATA = ROOT / "data" / "raw" / "loan_approval_data.csv"
ARTIFACT_DIR = ROOT / "ml" / "artifacts"
REPORT_DIR = ROOT / "reports"
FIGURE_DIR = REPORT_DIR / "figures"

RANDOM_STATE = 42
TARGET = "Loan_Approved"
ID_COL = "Applicant_ID"
TARGET_MAP = {"Yes": 1, "No": 0}

NUMERIC_FEATURES = [
    "Applicant_Income", "Coapplicant_Income", "Age", "Dependents", "Credit_Score",
    "Existing_Loans", "DTI_Ratio", "Savings", "Collateral_Value", "Loan_Amount", "Loan_Term",
]
CATEGORICAL_FEATURES = [
    "Employment_Status", "Marital_Status", "Loan_Purpose", "Property_Area",
    "Education_Level", "Gender", "Employer_Category",
]

# Sensitive attributes. They are kept in the stored application record (so fairness can be
# audited) but are NOT used as model inputs. Removing them does not by itself remove bias:
# other features can act as proxies; see reports/fairness_report.md.
SENSITIVE_FEATURES = ["Gender", "Marital_Status"]

MODEL_CATEGORICAL = [c for c in CATEGORICAL_FEATURES if c not in SENSITIVE_FEATURES]
MODEL_NUMERIC = list(NUMERIC_FEATURES)

ENGINEERED_FEATURES = [
    "Total_Income", "Loan_To_Income", "Collateral_Coverage", "Savings_To_Loan", "Est_Monthly_Installment",
]

# Valid ranges observed in the CSV, used for input validation in the API and form.
# They are deliberately the observed data range: the model has no evidence outside it.
NUMERIC_RANGES = {
    "Applicant_Income": (0, 1_000_000),
    "Coapplicant_Income": (0, 1_000_000),
    "Age": (18, 75),
    "Dependents": (0, 10),
    "Credit_Score": (300, 900),
    "Existing_Loans": (0, 20),
    "DTI_Ratio": (0.0, 1.0),
    "Savings": (0, 10_000_000),
    "Collateral_Value": (0, 10_000_000),
    "Loan_Amount": (1, 10_000_000),
    "Loan_Term": (1, 480),
}

MODEL_VERSION = "1.0.0"
MODEL_FILE = ARTIFACT_DIR / "creditwise_model.joblib"
METADATA_FILE = ARTIFACT_DIR / "model_metadata.json"
