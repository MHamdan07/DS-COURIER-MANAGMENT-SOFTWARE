from rest_framework import permissions
from core.permissions import can


class BaseMasterDataPermission(permissions.BasePermission):
    code_read: str = ""
    code_write: str = ""

    def has_permission(self, request, view):
        if not request.user or not request.user.is_authenticated:
            return False

        if getattr(request.user, "is_superuser", False):
            return True

        perm_code = self.code_read if request.method in permissions.SAFE_METHODS else self.code_write
        branch_id = getattr(request, "branch_id", None)
        return can(request.user, perm_code, branch_id=branch_id)


class FleetPermission(BaseMasterDataPermission):
    code_read = "fleet:read"
    code_write = "fleet:write"

    def has_permission(self, request, view):
        if not request.user or not request.user.is_authenticated:
            return False

        if getattr(request.user, "is_superuser", False):
            return True

        branch_id = getattr(request, "branch_id", None)
        if request.method in permissions.SAFE_METHODS:
            allowed_read_perms = [
                "fleet:read",
                "finance:read",
                "billing:read",
                "expenses:read",
                "fuel:read",
                "maintenance:read",
                "tyres:read",
                "tracking:read",
                "rrr:read",
                "jobs:read",
                "trips:read",
            ]
            return any(can(request.user, p, branch_id=branch_id) for p in allowed_read_perms)

        return can(request.user, self.code_write, branch_id=branch_id)


class DriverPermission(BaseMasterDataPermission):
    code_read = "drivers:read"
    code_write = "drivers:write"

    def has_permission(self, request, view):
        if not request.user or not request.user.is_authenticated:
            return False

        if getattr(request.user, "is_superuser", False) or getattr(request.user, "role", "") == "super_admin":
            return True

        branch_id = getattr(request, "branch_id", None)
        if request.method in permissions.SAFE_METHODS:
            return can(request.user, self.code_read, branch_id=branch_id)

        return can(request.user, self.code_write, branch_id=branch_id)


class CustomersPermission(BaseMasterDataPermission):
    code_read = "customers:read"
    code_write = "customers:write"

    def has_permission(self, request, view):
        if not request.user or not request.user.is_authenticated:
            return False

        if getattr(request.user, "is_superuser", False):
            return True

        branch_id = getattr(request, "branch_id", None)
        if request.method in permissions.SAFE_METHODS:
            return can(request.user, self.code_read, branch_id=branch_id)

        if request.method in ["POST", "PUT", "PATCH"]:
            return (
                can(request.user, self.code_write, branch_id=branch_id)
                or can(request.user, "customers:create", branch_id=branch_id)
                or can(request.user, "customers:finance_fields", branch_id=branch_id)
                or can(request.user, "contracts:create", branch_id=branch_id)
                or can(request.user, "ratecards:create", branch_id=branch_id)
                or can(request.user, "ratecards:activate", branch_id=branch_id)
            )

        return can(request.user, self.code_write, branch_id=branch_id)


class LocationsPermission(BaseMasterDataPermission):
    code_read = "locations:read"
    code_write = "locations:write"

    def has_permission(self, request, view):
        if not request.user or not request.user.is_authenticated:
            return False

        if getattr(request.user, "is_superuser", False):
            return True

        branch_id = getattr(request, "branch_id", None)
        if request.method in permissions.SAFE_METHODS:
            allowed_read_perms = [
                "locations:read",
                "fuel:read",
                "expenses:read",
                "trips:read",
                "jobs:read",
                "rrr:read",
                "maintenance:read",
                "finance:read",
                "billing:read",
            ]
            return any(can(request.user, p, branch_id=branch_id) for p in allowed_read_perms)

        return can(request.user, self.code_write, branch_id=branch_id)


class VendorsPermission(BaseMasterDataPermission):
    code_read = "vendors:read"
    code_write = "vendors:write"


class DocumentsPermission(BaseMasterDataPermission):
    code_read = "documents:read"
    code_write = "documents:write"
