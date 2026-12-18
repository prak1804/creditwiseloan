from django.contrib import admin
from django.contrib.auth.admin import UserAdmin as BaseUserAdmin
from django.contrib.auth.forms import UserChangeForm, UserCreationForm

from .models import User


class CreateForm(UserCreationForm):
    class Meta:
        model = User
        fields = ("email", "full_name", "role")


class ChangeForm(UserChangeForm):
    class Meta:
        model = User
        fields = ("email", "full_name", "role", "is_active", "is_staff")


@admin.register(User)
class UserAdmin(BaseUserAdmin):
    form, add_form = ChangeForm, CreateForm
    list_display = ("email", "full_name", "role", "is_active", "created_at")
    list_filter = ("role", "is_active")
    search_fields = ("email", "full_name")
    ordering = ("email",)
    readonly_fields = ("created_at", "last_login")
    fieldsets = ((None, {"fields": ("email", "password")}), ("Profile", {"fields": ("full_name", "role")}),
                 ("Access", {"fields": ("is_active", "is_staff", "is_superuser", "groups")}), ("Dates", {"fields": ("created_at", "last_login")}))
    add_fieldsets = ((None, {"classes": ("wide",), "fields": ("email", "full_name", "role", "password1", "password2")}),)
