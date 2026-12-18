from apps.accounts.models import User

VALID = {
    "applicant_name": "Priya Sharma", "applicant_email": "priya@example.com",
    "applicant_income": 14500, "coapplicant_income": 4200, "employment_status": "Salaried", "employer_category": "Private",
    "age": 34, "marital_status": "Married", "dependents": 1, "education_level": "Graduate", "gender": "Female",
    "property_area": "Urban", "credit_score": 760, "existing_loans": 1, "dti_ratio": 0.22, "savings": 12500,
    "collateral_value": 30000, "loan_amount": 20000, "loan_term": 48, "loan_purpose": "Home",
}
WEAK = {**VALID, "applicant_name": "Arjun Rao", "credit_score": 565, "dti_ratio": 0.57, "applicant_income": 2600, "loan_amount": 38000}
PASSWORD = "Str0ng-Test-Passw0rd"


def officer(email="officer@test.local"):
    return User.objects.create_user(email=email, password=PASSWORD, full_name="Olive Officer")


def admin(email="admin@test.local"):
    return User.objects.create_superuser(email=email, password=PASSWORD, full_name="Adam Admin")
