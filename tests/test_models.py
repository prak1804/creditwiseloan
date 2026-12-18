"""Database layer: constraints, relationships, references, password hashing."""
from django.db import IntegrityError, transaction
from django.test import TestCase

from apps.applications.models import LoanApplication
from apps.predictions.models import Prediction
from apps.reviews.models import Review

from .factories import PASSWORD, VALID, officer


def make_app(user, **over):
    data = {k: v for k, v in VALID.items()}
    data.update(over)
    return LoanApplication.objects.create(created_by=user, **data)


class ModelTests(TestCase):
    def setUp(self):
        self.user = officer()

    def test_password_is_hashed(self):
        self.assertNotEqual(self.user.password, PASSWORD)
        self.assertTrue(self.user.password.startswith("pbkdf2_sha256$"))
        self.assertTrue(self.user.check_password(PASSWORD))

    def test_email_is_normalised_and_unique(self):
        from apps.accounts.models import User
        with self.assertRaises(IntegrityError), transaction.atomic():
            User.objects.create_user(email="OFFICER@test.local", password=PASSWORD, full_name="Dup")

    def test_reference_generated(self):
        app = make_app(self.user)
        self.assertEqual(app.reference, f"CW-{app.pk:06d}")
        self.assertEqual(app.status, LoanApplication.Status.SUBMITTED)

    def test_db_check_constraints(self):
        for field, bad in [("credit_score", 950), ("dti_ratio", 1.5), ("age", 12), ("loan_amount", 0)]:
            with self.subTest(field=field), self.assertRaises(IntegrityError), transaction.atomic():
                make_app(self.user, **{field: bad})

    def test_prediction_constraints_and_cascade(self):
        app = make_app(self.user)
        with self.assertRaises(IntegrityError), transaction.atomic():
            Prediction.objects.create(application=app, recommendation="APPROVE", score=1.5, threshold=.5, model_name="x",
                                      model_version="1", created_by=self.user)
        p = Prediction.objects.create(application=app, recommendation="APPROVE", score=.8, threshold=.5, model_name="x",
                                      model_version="1", created_by=self.user)
        Review.objects.create(application=app, prediction=p, reviewer=self.user, decision="APPROVED", notes="fine notes", agrees_with_model=True)
        self.assertEqual(app.latest_prediction, p)
        self.assertEqual(app.latest_review.decision, "APPROVED")

    def test_to_model_input_has_exact_feature_names(self):
        from ml import config
        app = make_app(self.user)
        self.assertEqual(set(app.to_model_input()), set(config.NUMERIC_FEATURES + config.CATEGORICAL_FEATURES))

    def test_choices_match_model_schema(self):
        from apps.applications import choices as C
        from apps.ml_service.service import metadata
        cats = metadata()["feature_schema"]["categorical"]
        pairs = {"Employment_Status": C.EmploymentStatus, "Marital_Status": C.MaritalStatus, "Loan_Purpose": C.LoanPurpose,
                 "Property_Area": C.PropertyArea, "Education_Level": C.EducationLevel, "Gender": C.Gender, "Employer_Category": C.EmployerCategory}
        for col, enum in pairs.items():
            self.assertEqual(sorted(enum.values), sorted(cats[col]), col)
