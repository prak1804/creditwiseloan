from rest_framework.permissions import BasePermission

from .models import User


class IsStaffRole(BasePermission):
    """Authenticated, active user with an Admin or Loan Officer role."""
    message = "Authentication with an Admin or Loan Officer account is required."

    def has_permission(self, request, view):
        u = request.user
        return bool(u and u.is_authenticated and u.is_active and u.role in (User.Role.ADMIN, User.Role.OFFICER))


class IsAdminRole(BasePermission):
    message = "Admin role required."

    def has_permission(self, request, view):
        u = request.user
        return bool(u and u.is_authenticated and u.role == User.Role.ADMIN)


def can_review(user, application) -> tuple[bool, str]:
    """Officers review applications pending review. Admins may also override a completed review."""
    if application.status == application.Status.PENDING_REVIEW:
        return True, ""
    if application.status in (application.Status.APPROVED, application.Status.REJECTED):
        if user.role == User.Role.ADMIN:
            return True, ""
        return False, "This application already has a final decision. Only an Admin can override it."
    return False, "A model recommendation is required before a human review can be recorded."
