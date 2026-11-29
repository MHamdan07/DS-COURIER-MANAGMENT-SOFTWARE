from rest_framework.permissions import SAFE_METHODS, BasePermission
from core.permissions import can, is_user_signatory_for_document


class RRRPermission(BasePermission):
    def has_permission(self, request, view):
        if not request.user or not request.user.is_authenticated:
            return False
        if getattr(request.user, "is_superuser", False):
            return True
        if request.method in SAFE_METHODS:
            if can(request.user, "rrr:read"):
                return True
            pk = view.kwargs.get("pk")
            if pk and is_user_signatory_for_document(request.user, "rrr", pk):
                return True
            return False
        return can(request.user, "rrr:write")

    def has_object_permission(self, request, view, obj):
        if not request.user or not request.user.is_authenticated:
            return False
        if getattr(request.user, "is_superuser", False):
            return True
        if request.method in SAFE_METHODS:
            return can(request.user, "rrr:read") or is_user_signatory_for_document(request.user, "rrr", obj.id)
        return can(request.user, "rrr:write")


class JobsPermission(BasePermission):
    def has_permission(self, request, view):
        if not request.user or not request.user.is_authenticated:
            return False
        if getattr(request.user, "is_superuser", False):
            return True
        if request.method in SAFE_METHODS:
            if can(request.user, "jobs:read"):
                return True
            pk = view.kwargs.get("pk")
            if pk and is_user_signatory_for_document(request.user, "job", pk):
                return True
            return False
        return can(request.user, "jobs:write")

    def has_object_permission(self, request, view, obj):
        if not request.user or not request.user.is_authenticated:
            return False
        if getattr(request.user, "is_superuser", False):
            return True
        if request.method in SAFE_METHODS:
            return can(request.user, "jobs:read") or is_user_signatory_for_document(request.user, "job", obj.id)
        return can(request.user, "jobs:write")


class DispatchPermission(BasePermission):
    """
    Dispatches are read using 'jobs:read' permission (backup parity).
    Creating or modifying dispatches requires 'dispatch:write'.
    """

    def has_permission(self, request, view):
        if not request.user or not request.user.is_authenticated:
            return False
        if getattr(request.user, "is_superuser", False):
            return True
        if request.method in SAFE_METHODS:
            if can(request.user, "jobs:read"):
                return True
            pk = view.kwargs.get("pk")
            if pk and is_user_signatory_for_document(request.user, "dispatch", pk):
                return True
            return False
        return can(request.user, "dispatch:write")

    def has_object_permission(self, request, view, obj):
        if not request.user or not request.user.is_authenticated:
            return False
        if getattr(request.user, "is_superuser", False):
            return True
        if request.method in SAFE_METHODS:
            return can(request.user, "jobs:read") or is_user_signatory_for_document(request.user, "dispatch", obj.id)
        return can(request.user, "dispatch:write")


class TripsPermission(BasePermission):
    def has_permission(self, request, view):
        if not request.user or not request.user.is_authenticated:
            return False
        if getattr(request.user, "is_superuser", False):
            return True
        if request.method in SAFE_METHODS:
            if can(request.user, "trips:read"):
                return True
            pk = view.kwargs.get("pk")
            if pk and is_user_signatory_for_document(request.user, "trip", pk):
                return True
            return False
        return can(request.user, "trips:write")

    def has_object_permission(self, request, view, obj):
        if not request.user or not request.user.is_authenticated:
            return False
        if getattr(request.user, "is_superuser", False):
            return True
        if request.method in SAFE_METHODS:
            return can(request.user, "trips:read") or is_user_signatory_for_document(request.user, "trip", obj.id)
        return can(request.user, "trips:write")


class ExceptionsPermission(BasePermission):
    def has_permission(self, request, view):
        if not request.user or not request.user.is_authenticated:
            return False
        if getattr(request.user, "is_superuser", False):
            return True
        if request.method in SAFE_METHODS:
            allowed_read = [
                "exceptions:read",
                "expenses:read",
                "fuel:read",
                "jobs:read",
                "trips:read",
                "rrr:read",
            ]
            return any(can(request.user, p) for p in allowed_read)
        return can(request.user, "exceptions:write")
