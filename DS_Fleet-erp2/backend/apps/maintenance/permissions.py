from rest_framework.permissions import SAFE_METHODS, BasePermission
from core.permissions import can


class MaintenancePermission(BasePermission):
    def has_permission(self, request, view):
        if not request.user or not request.user.is_authenticated:
            return False
        if getattr(request.user, "is_superuser", False):
            return True
        if request.method in SAFE_METHODS:
            return can(request.user, "maintenance:read")
        return can(request.user, "maintenance:write")


class InventoryPermission(BasePermission):
    def has_permission(self, request, view):
        if not request.user or not request.user.is_authenticated:
            return False
        if getattr(request.user, "is_superuser", False):
            return True
        if request.method in SAFE_METHODS:
            return (
                can(request.user, "inventory:read")
                or can(request.user, "inventory:write")
                or can(request.user, "parts:issue")
            )
        return can(request.user, "inventory:write") or can(request.user, "parts:issue")


class InventoryAdjustPermission(BasePermission):
    def has_permission(self, request, view):
        if not request.user or not request.user.is_authenticated:
            return False
        if getattr(request.user, "is_superuser", False):
            return True
        return can(request.user, "inventory:adjust")


class TyresPermission(BasePermission):
    def has_permission(self, request, view):
        if not request.user or not request.user.is_authenticated:
            return False
        if getattr(request.user, "is_superuser", False):
            return True
        if request.method in SAFE_METHODS:
            return (
                can(request.user, "tyres:read")
                or can(request.user, "tyres:manage")
                or can(request.user, "tyres:write")
            )
        return can(request.user, "tyres:manage") or can(request.user, "tyres:write")


class AssetsPermission(BasePermission):
    def has_permission(self, request, view):
        if not request.user or not request.user.is_authenticated:
            return False
        if getattr(request.user, "is_superuser", False):
            return True
        if request.method in SAFE_METHODS:
            return can(request.user, "assets:read")
        return can(request.user, "assets:write")
