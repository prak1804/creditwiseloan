"""Import rows from the dataset as *new* applications (for demos), then run the real model on them.

* Historical labels are never imported: imported applications start in SUBMITTED status and go
  through the same prediction → human review workflow as web submissions.
* Only rows with every input present are imported (DB fields are required).
* Unlabelled rows (the 50 with no historical decision) are imported first.
* The dataset has no dates or names: submission time is the import time and the name is
  "Dataset applicant #<Applicant_ID>". No dates or trends are invented.

    python manage.py import_csv_applications --limit 60 --predict --as admin@example.com
"""
import pandas as pd
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from apps.accounts.models import User
from apps.applications.models import LoanApplication
from apps.applications.services import create_application, run_prediction
from ml import config

MAP = {"Applicant_Income": "applicant_income", "Coapplicant_Income": "coapplicant_income", "Employment_Status": "employment_status",
       "Age": "age", "Marital_Status": "marital_status", "Dependents": "dependents", "Credit_Score": "credit_score",
       "Existing_Loans": "existing_loans", "DTI_Ratio": "dti_ratio", "Savings": "savings", "Collateral_Value": "collateral_value",
       "Loan_Amount": "loan_amount", "Loan_Term": "loan_term", "Loan_Purpose": "loan_purpose", "Property_Area": "property_area",
       "Education_Level": "education_level", "Gender": "gender", "Employer_Category": "employer_category"}
INTS = {"age", "dependents", "credit_score", "existing_loans", "loan_term"}


class Command(BaseCommand):
    help = "Import complete dataset rows as new applications (labels are not imported)."

    def add_arguments(self, p):
        p.add_argument("--limit", type=int, default=18, help="Target total number of imported applications (idempotent)")
        p.add_argument("--predict", action="store_true", help="Run the trained model on each imported application")
        p.add_argument("--as", dest="email", help="Email of the user recorded as creator (default: first admin)")
        p.add_argument("--csv", default=str(config.RAW_DATA))

    def handle(self, limit, predict, email, csv, **_):
        user = User.objects.filter(email=email.lower()).first() if email else User.objects.filter(role=User.Role.ADMIN).order_by("id").first()
        if not user:
            raise CommandError("No user found. Create an admin first (python manage.py ensure_admin).")
        df = pd.read_csv(csv)
        df = df[df[list(MAP)].notna().all(axis=1) & df[config.ID_COL].notna()].copy()
        df["_unlabelled"] = df[config.TARGET].isna()
        df = df.sort_values(["_unlabelled", config.ID_COL], ascending=[False, True])
        existing = set(LoanApplication.objects.filter(source=LoanApplication.Source.CSV_IMPORT).values_list("source_applicant_id", flat=True))
        created = predicted = 0
        remaining = max(0, limit - len(existing))
        for _, row in df.iterrows():
            if created >= remaining:
                break
            aid = int(row[config.ID_COL])
            if aid in existing:
                continue
            data = {f: (int(row[c]) if f in INTS else row[c]) for c, f in MAP.items()}
            with transaction.atomic():
                app = create_application(user, applicant_name=f"Dataset applicant #{aid}", source=LoanApplication.Source.CSV_IMPORT,
                                         source_applicant_id=aid, **data)
            created += 1
            if predict:
                run_prediction(app, user); predicted += 1
        self.stdout.write(self.style.SUCCESS(f"Imported {created} applications; ran {predicted} predictions."))
