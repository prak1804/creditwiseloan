from django.contrib import admin

from .models import Review


@admin.register(Review)
class ReviewAdmin(admin.ModelAdmin):
    list_display = ("application", "decision", "reviewer", "agrees_with_model", "is_override", "created_at")
    list_filter = ("decision", "agrees_with_model", "is_override")
    readonly_fields = [f.name for f in Review._meta.fields]

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False
