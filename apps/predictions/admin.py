from django.contrib import admin

from .models import Prediction


@admin.register(Prediction)
class PredictionAdmin(admin.ModelAdmin):
    list_display = ("application", "recommendation", "score", "model_version", "created_by", "created_at")
    list_filter = ("recommendation", "model_version")
    readonly_fields = [f.name for f in Prediction._meta.fields]

    def has_add_permission(self, request):
        return False  # predictions come only from the model service

    def has_change_permission(self, request, obj=None):
        return False
