"""Categorical vocabularies taken from the actual CSV (not the PDF, which differs; see
reports/data_quality_report.md). A test asserts these match the model's feature schema."""
from django.db import models


class EmploymentStatus(models.TextChoices):
    SALARIED = "Salaried"
    SELF_EMPLOYED = "Self-employed", "Self-employed"
    CONTRACT = "Contract"
    UNEMPLOYED = "Unemployed"


class MaritalStatus(models.TextChoices):
    MARRIED = "Married"
    SINGLE = "Single"


class LoanPurpose(models.TextChoices):
    HOME = "Home"
    CAR = "Car"
    EDUCATION = "Education"
    PERSONAL = "Personal"
    BUSINESS = "Business"


class PropertyArea(models.TextChoices):
    URBAN = "Urban"
    SEMIURBAN = "Semiurban", "Semi-urban"
    RURAL = "Rural"


class EducationLevel(models.TextChoices):
    GRADUATE = "Graduate"
    NOT_GRADUATE = "Not Graduate", "Not graduate"


class Gender(models.TextChoices):
    MALE = "Male"
    FEMALE = "Female"


class EmployerCategory(models.TextChoices):
    GOVERNMENT = "Government"
    PRIVATE = "Private"
    MNC = "MNC"
    BUSINESS = "Business"
    UNEMPLOYED = "Unemployed"


LOAN_TERMS = [12, 24, 36, 48, 60, 72, 84]  # the only values present in the data
