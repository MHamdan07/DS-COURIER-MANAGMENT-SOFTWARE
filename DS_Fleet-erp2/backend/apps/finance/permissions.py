from rest_framework.permissions import SAFE_METHODS, BasePermission
from core.permissions import can


class FinanceConfigPermission(BasePermission):
    """
    Permission class for configuring Chart of Accounts and Posting Rules.
    Read -> finance:read
    Write -> finance:configure
    """

    def has_permission(self, request, view):
        if not request.user or not request.user.is_authenticated:
            return False
        if getattr(request.user, "is_superuser", False):
            return True
        if request.method in SAFE_METHODS:
            return can(request.user, "finance:read")
        return can(request.user, "finance:configure")

    def has_object_permission(self, request, view, obj):
        return self.has_permission(request, view)


class FinanceReadPermission(BasePermission):
    """
    Permission class for read-only access to financial postings and balances.
    """

    def has_permission(self, request, view):
        if not request.user or not request.user.is_authenticated:
            return False
        if getattr(request.user, "is_superuser", False):
            return True
        return can(request.user, "finance:read")

    def has_object_permission(self, request, view, obj):
        return self.has_permission(request, view)


class FinancePostPermission(BasePermission):
    """
    Permission class for posting or retrying financial postings.
    """

    def has_permission(self, request, view):
        if not request.user or not request.user.is_authenticated:
            return False
        if getattr(request.user, "is_superuser", False):
            return True
        return can(request.user, "finance:post")

    def has_object_permission(self, request, view, obj):
        return self.has_permission(request, view)


class CreditPositionPermission(BasePermission):
    """
    Permission class for viewing customer credit positions.
    Accessible with finance:read or billing:read.
    """

    def has_permission(self, request, view):
        if not request.user or not request.user.is_authenticated:
            return False
        if getattr(request.user, "is_superuser", False):
            return True
        return can(request.user, "finance:read") or can(request.user, "billing:read")

    def has_object_permission(self, request, view, obj):
        return self.has_permission(request, view)
