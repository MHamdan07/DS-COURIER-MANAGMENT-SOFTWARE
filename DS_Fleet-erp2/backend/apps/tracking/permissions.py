from rest_framework.permissions import SAFE_METHODS, BasePermission
from core.permissions import can


class TrackingPermission(BasePermission):
    """
    Standard CRUD permission for tracking resources:
    - Safe methods (GET, HEAD, OPTIONS): 'tracking:read'
    - Unsafe methods (POST, PATCH, PUT, DELETE): 'tracking:write'
    """

    def has_permission(self, request, view):
        if not request.user or not request.user.is_authenticated:
            return False
        if getattr(request.user, "is_superuser", False):
            return True
        if request.method in SAFE_METHODS:
            return can(request.user, "tracking:read")
        return can(request.user, "tracking:write")


class TrackingReadPermission(BasePermission):
    def has_permission(self, request, view):
        if not request.user or not request.user.is_authenticated:
            return False
        if getattr(request.user, "is_superuser", False):
            return True
        return can(request.user, "tracking:read")


class TrackingWritePermission(BasePermission):
    def has_permission(self, request, view):
        if not request.user or not request.user.is_authenticated:
            return False
        if getattr(request.user, "is_superuser", False):
            return True
        return can(request.user, "tracking:write")
