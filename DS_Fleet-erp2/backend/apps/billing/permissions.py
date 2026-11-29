from rest_framework.permissions import SAFE_METHODS, BasePermission
from core.permissions import can


class BillingPermission(BasePermission):
    def has_permission(self, request, view):
        if not request.user or not request.user.is_authenticated:
            return False
        if getattr(request.user, "is_superuser", False):
            return True
        branch_id = getattr(request, "branch_id", None)
        if request.method in SAFE_METHODS:
            return can(request.user, "billing:read", branch_id=branch_id)
        return can(request.user, "billing:write", branch_id=branch_id)

    def has_object_permission(self, request, view, obj):
        if not request.user or not request.user.is_authenticated:
            return False
        if getattr(request.user, "is_superuser", False):
            return True
        branch_id = getattr(obj, "branch_id", None)
        if request.method in SAFE_METHODS:
            return can(request.user, "billing:read", branch_id=branch_id)
        return can(request.user, "billing:write", branch_id=branch_id)


class NotesPermission(BasePermission):
    def has_permission(self, request, view):
        if not request.user or not request.user.is_authenticated:
            return False
        if getattr(request.user, "is_superuser", False):
            return True
        branch_id = getattr(request, "branch_id", None)
        if request.method in SAFE_METHODS:
            return can(request.user, "billing:read", branch_id=branch_id)
        return can(request.user, "notes:write", branch_id=branch_id)

    def has_object_permission(self, request, view, obj):
        if not request.user or not request.user.is_authenticated:
            return False
        if getattr(request.user, "is_superuser", False):
            return True
        branch_id = getattr(obj, "branch_id", getattr(getattr(obj, "invoice", None), "branch_id", None))
        if request.method in SAFE_METHODS:
            return can(request.user, "billing:read", branch_id=branch_id)
        return can(request.user, "notes:write", branch_id=branch_id)
