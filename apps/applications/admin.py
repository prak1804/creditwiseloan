from django.contrib import admin

from .models import LoanApplication


@admin.register(LoanApplication)
class LoanApplicationAdmin(admin.ModelAdmin):
    list_display = ("reference", "applicant_name", "loan_amount", "loan_purpose", "status", "source", "submitted_at")
    list_filter = ("status", "source", "loan_purpose", "property_area")
    search_fields = ("reference", "applicant_name", "applicant_email")
    readonly_fields = ("reference", "submitted_at", "updated_at")
