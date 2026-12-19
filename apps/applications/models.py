from django.conf import settings
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.db.models import Q

from . import choices as C

MODEL_FIELDS = [  # exact input names expected by the ML pipeline
    "Applicant_Income", "Coapplicant_Income", "Employment_Status", "Age", "Marital_Status", "Dependents",
    "Credit_Score", "Existing_Loans", "DTI_Ratio", "Savings", "Collateral_Value", "Loan_Amount", "Loan_Term",
    "Loan_Purpose", "Property_Area", "Education_Level", "Gender", "Employer_Category",
]


class LoanApplication(models.Model):
    class Status(models.TextChoices):
        SUBMITTED = "SUBMITTED", "Submitted"
        PENDING_REVIEW = "PENDING_REVIEW", "Pending review"
        APPROVED = "APPROVED", "Approved"
        REJECTED = "REJECTED", "Rejected"

    class Source(models.TextChoices):
        WEB = "WEB", "Web form / API"
        CSV_IMPORT = "CSV_IMPORT", "Imported from dataset"
        SELF_SERVICE = "SELF_SERVICE", "Applicant self-service"

    reference = models.CharField(max_length=20, unique=True, editable=False)
    applicant_name = models.CharField(max_length=150)
    applicant_email = models.EmailField(blank=True)

    # applicant information
    applicant_income = models.DecimalField(max_digits=12, decimal_places=2, validators=[MinValueValidator(0)], help_text="Monthly")
    coapplicant_income = models.DecimalField(max_digits=12, decimal_places=2, validators=[MinValueValidator(0)], help_text="Monthly")
    employment_status = models.CharField(max_length=20, choices=C.EmploymentStatus.choices)
    employer_category = models.CharField(max_length=20, choices=C.EmployerCategory.choices)
    age = models.PositiveSmallIntegerField(validators=[MinValueValidator(18), MaxValueValidator(75)])
    marital_status = models.CharField(max_length=10, choices=C.MaritalStatus.choices)
    dependents = models.PositiveSmallIntegerField(validators=[MaxValueValidator(10)])
    education_level = models.CharField(max_length=20, choices=C.EducationLevel.choices)
    gender = models.CharField(max_length=10, choices=C.Gender.choices)
    property_area = models.CharField(max_length=12, choices=C.PropertyArea.choices)

    # credit & financial information
    credit_score = models.PositiveSmallIntegerField(validators=[MinValueValidator(300), MaxValueValidator(900)])
    existing_loans = models.PositiveSmallIntegerField(validators=[MaxValueValidator(20)])
    dti_ratio = models.DecimalField(max_digits=4, decimal_places=3, validators=[MinValueValidator(0), MaxValueValidator(1)])
    savings = models.DecimalField(max_digits=14, decimal_places=2, validators=[MinValueValidator(0)])
    collateral_value = models.DecimalField(max_digits=14, decimal_places=2, validators=[MinValueValidator(0)])

    # loan details
    loan_amount = models.DecimalField(max_digits=14, decimal_places=2, validators=[MinValueValidator(1)])
    loan_term = models.PositiveSmallIntegerField(validators=[MinValueValidator(1), MaxValueValidator(480)], help_text="Months")
    loan_purpose = models.CharField(max_length=20, choices=C.LoanPurpose.choices)

    status = models.CharField(max_length=20, choices=Status.choices, default=Status.SUBMITTED, db_index=True)
    source = models.CharField(max_length=12, choices=Source.choices, default=Source.WEB)
    source_applicant_id = models.PositiveIntegerField(null=True, blank=True, help_text="Applicant_ID from the CSV (imports only)")
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="applications", null=True, blank=True,
                                   help_text="Staff member who entered it; empty for applicant self-service submissions")
    submitted_at = models.DateTimeField(auto_now_add=True, db_index=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-submitted_at", "-id"]
        indexes = [models.Index(fields=["status", "submitted_at"]), models.Index(fields=["loan_purpose"]), models.Index(fields=["applicant_name"])]
        constraints = [
            models.CheckConstraint(condition=Q(credit_score__gte=300) & Q(credit_score__lte=900), name="app_credit_score_range"),
            models.CheckConstraint(condition=Q(dti_ratio__gte=0) & Q(dti_ratio__lte=1), name="app_dti_range"),
            models.CheckConstraint(condition=Q(age__gte=18) & Q(age__lte=75), name="app_age_range"),
            models.CheckConstraint(condition=Q(loan_amount__gt=0), name="app_loan_amount_positive"),
            models.CheckConstraint(condition=Q(applicant_income__gte=0) & Q(coapplicant_income__gte=0) & Q(savings__gte=0) & Q(collateral_value__gte=0), name="app_money_non_negative"),
            models.CheckConstraint(condition=Q(status__in=["SUBMITTED", "PENDING_REVIEW", "APPROVED", "REJECTED"]), name="app_status_valid"),
            models.UniqueConstraint(fields=["source_applicant_id"], condition=Q(source="CSV_IMPORT"), name="app_unique_csv_import"),
        ]

    def __str__(self):
        return f"{self.reference} — {self.applicant_name}"

    def save(self, *args, **kwargs):
        creating = self.pk is None
        if creating and not self.reference:
            self.reference = "TMP"
        super().save(*args, **kwargs)
        if self.reference == "TMP":
            self.reference = f"CW-{self.pk:06d}"
            super().save(update_fields=["reference"])

    @property
    def total_income(self):
        return self.applicant_income + self.coapplicant_income

    def to_model_input(self) -> dict:
        """Map DB fields to the exact feature names the trained pipeline expects."""
        return {
            "Applicant_Income": float(self.applicant_income), "Coapplicant_Income": float(self.coapplicant_income),
            "Employment_Status": self.employment_status, "Age": self.age, "Marital_Status": self.marital_status,
            "Dependents": self.dependents, "Credit_Score": self.credit_score, "Existing_Loans": self.existing_loans,
            "DTI_Ratio": float(self.dti_ratio), "Savings": float(self.savings), "Collateral_Value": float(self.collateral_value),
            "Loan_Amount": float(self.loan_amount), "Loan_Term": self.loan_term, "Loan_Purpose": self.loan_purpose,
            "Property_Area": self.property_area, "Education_Level": self.education_level, "Gender": self.gender,
            "Employer_Category": self.employer_category,
        }

    @property
    def latest_prediction(self):
        return self.predictions.order_by("-created_at", "-id").first()

    @property
    def latest_review(self):
        return self.reviews.order_by("-created_at", "-id").first()
