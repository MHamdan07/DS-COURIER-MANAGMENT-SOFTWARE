from rest_framework.permissions import SAFE_METHODS, BasePermission
from core.permissions import can


class FuelPermission(BasePermission):
    def has_permission(self, request, view):
        if not request.user or not request.user.is_authenticated:
            return False
        if getattr(request.user, "is_superuser", False):
            return True
        branch_id = getattr(request, "branch_id", None)
        if request.method in SAFE_METHODS:
            return (
                can(request.user, "fuel:read", branch_id=branch_id)
                or can(request.user, "fuel:write", branch_id=branch_id)
                or can(request.user, "fuel:create", branch_id=branch_id)
            )
        if request.method == "POST":
            return (
                can(request.user, "fuel:create", branch_id=branch_id)
                or can(request.user, "fuel:write", branch_id=branch_id)
            )
        return can(request.user, "fuel:write", branch_id=branch_id)


class ExpensePermission(BasePermission):
    def has_permission(self, request, view):
        if not request.user or not request.user.is_authenticated:
            return False
        if getattr(request.user, "is_superuser", False):
            return True
        branch_id = getattr(request, "branch_id", None)
        if request.method in SAFE_METHODS:
            return (
                can(request.user, "expenses:read", branch_id=branch_id)
                or can(request.user, "expenses:write", branch_id=branch_id)
                or can(request.user, "trip_expenses:create", branch_id=branch_id)
            )
        if request.method == "POST":
            return (
                can(request.user, "trip_expenses:create", branch_id=branch_id)
                or can(request.user, "expenses:write", branch_id=branch_id)
            )
        return can(request.user, "expenses:write", branch_id=branch_id)


class ExpenseReconcilePermission(BasePermission):
    def has_permission(self, request, view):
        if not request.user or not request.user.is_authenticated:
            return False
        if getattr(request.user, "is_superuser", False):
            return True
        return can(request.user, "expenses:reconcile")


class AdvancePermission(BasePermission):
    def has_permission(self, request, view):
        if not request.user or not request.user.is_authenticated:
            return False
        if getattr(request.user, "is_superuser", False):
            return True
        branch_id = getattr(request, "branch_id", None)
        if request.method in SAFE_METHODS:
            return (
                can(request.user, "expenses:read", branch_id=branch_id)
                or can(request.user, "advances:write", branch_id=branch_id)
                or can(request.user, "advances:issue", branch_id=branch_id)
            )
        if request.method == "POST":
            return (
                can(request.user, "advances:issue", branch_id=branch_id)
                or can(request.user, "advances:write", branch_id=branch_id)
            )
        return can(request.user, "advances:write", branch_id=branch_id)


class IncentivePermission(BasePermission):
    def has_permission(self, request, view):
        if not request.user or not request.user.is_authenticated:
            return False
        if getattr(request.user, "is_superuser", False):
            return True
        branch_id = getattr(request, "branch_id", None)
        if request.method in SAFE_METHODS:
            return can(request.user, "expenses:read", branch_id=branch_id) or can(request.user, "fuel:read", branch_id=branch_id)
        return can(request.user, "incentives:write", branch_id=branch_id)


class CostAllocationPermission(BasePermission):
    def has_permission(self, request, view):
        if not request.user or not request.user.is_authenticated:
            return False
        if getattr(request.user, "is_superuser", False):
            return True
        if request.method in SAFE_METHODS:
            return can(request.user, "expenses:read") or can(request.user, "costs:allocate") or can(request.user, "cost_allocation:execute")
        return can(request.user, "costs:allocate") or can(request.user, "cost_allocation:execute")
