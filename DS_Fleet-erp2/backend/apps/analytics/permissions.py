from rest_framework.permissions import SAFE_METHODS, BasePermission
from core.permissions import can


class AnalyticsReadPermission(BasePermission):
    """
    Grants access if user has 'analytics:read' permission.
    Respects branch_id if passed in request/view or object.
    """

    def has_permission(self, request, view):
        if not request.user or not request.user.is_authenticated:
            return False
        if getattr(request.user, "is_superuser", False):
            return True
        branch_id = (
            request.query_params.get("branch_id")
            or getattr(request, "branch_id", None)
            or getattr(view, "branch_id", None)
        )
        return can(request.user, "analytics:read", branch_id=branch_id)

    def has_object_permission(self, request, view, obj):
        if not request.user or not request.user.is_authenticated:
            return False
        if getattr(request.user, "is_superuser", False):
            return True
        branch_id = (
            getattr(obj, "branch_id", None)
            or getattr(getattr(obj, "vehicle", None), "home_branch_id", None)
            or getattr(obj, "home_branch_id", None)
        )
        return can(request.user, "analytics:read", branch_id=branch_id)


class AnalyticsExecutivePermission(BasePermission):
    """
    Grants access if user has 'analytics:executive' permission.
    """

    def has_permission(self, request, view):
        if not request.user or not request.user.is_authenticated:
            return False
        if getattr(request.user, "is_superuser", False):
            return True
        return can(request.user, "analytics:executive")

    def has_object_permission(self, request, view, obj):
        return self.has_permission(request, view)


class AnalyticsConfigurePermission(BasePermission):
    """
    Grants access if user has 'analytics:configure' permission.
    """

    def has_permission(self, request, view):
        if not request.user or not request.user.is_authenticated:
            return False
        if getattr(request.user, "is_superuser", False):
            return True
        return can(request.user, "analytics:configure")

    def has_object_permission(self, request, view, obj):
        return self.has_permission(request, view)


class TargetPermission(BasePermission):
    """
    Permission class for Targets CRUD:
    - Read (GET, HEAD, OPTIONS): analytics:read
    - Write (POST, PUT, PATCH, DELETE): analytics:configure
    """

    def has_permission(self, request, view):
        if not request.user or not request.user.is_authenticated:
            return False
        if getattr(request.user, "is_superuser", False):
            return True
        if request.method in SAFE_METHODS:
            return can(request.user, "analytics:read")
        return can(request.user, "analytics:configure")

    def has_object_permission(self, request, view, obj):
        return self.has_permission(request, view)
