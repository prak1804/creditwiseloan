from decimal import Decimal

from django import forms

from .choices import LOAN_TERMS
from .models import LoanApplication

APPLICANT_FIELDS = [
    "applicant_name", "applicant_email", "age", "dependents", "education_level", "gender", "marital_status",
    "employment_status", "employer_category", "property_area", "applicant_income", "coapplicant_income",
    "credit_score", "existing_loans", "dti_ratio", "savings", "collateral_value", "loan_amount", "loan_term", "loan_purpose",
]


class SelfServiceApplicationForm(forms.ModelForm):
    """Public application form. Validation comes from the model's validators plus the rules below."""
    applicant_email = forms.EmailField(max_length=254, help_text="We'll send your reference and decision here.")
    loan_term = forms.TypedChoiceField(choices=[(t, f"{t} months") for t in LOAN_TERMS], coerce=int)
    dti_ratio = forms.DecimalField(min_value=Decimal("0"), max_value=Decimal("1"), max_digits=4, decimal_places=3)
    consent = forms.BooleanField(error_messages={"required": "Please confirm the declaration to continue."})
    website = forms.CharField(required=False)  # honeypot: hidden from people, filled in by simple bots

    class Meta:
        model = LoanApplication
        fields = APPLICANT_FIELDS

    def clean_applicant_name(self):
        name = " ".join(self.cleaned_data["applicant_name"].split())
        if len(name) < 2:
            raise forms.ValidationError("Enter your full name.")
        return name

    def clean_applicant_email(self):
        return self.cleaned_data["applicant_email"].strip().lower()

    def clean(self):
        data = super().clean()
        if data.get("employment_status") == "Unemployed" and data.get("employer_category") not in (None, "Unemployed"):
            self.add_error("employer_category", "Choose 'Unemployed' if you are not currently employed.")
        return data


class StatusLookupForm(forms.Form):
    reference = forms.CharField(max_length=20)
    email = forms.EmailField()

    def clean_reference(self):
        return self.cleaned_data["reference"].strip().upper()

    def clean_email(self):
        return self.cleaned_data["email"].strip().lower()
