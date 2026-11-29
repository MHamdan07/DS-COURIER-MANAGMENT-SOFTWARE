from rest_framework import permissions
from core.permissions import can


class PlatformPermission(permissions.BasePermission):
    """
    Checks if acting user has the required permission code.
    View class must define `required_permission = 'module:action'`.
    """

    required_permission = None

    def has_permission(self, request, view):
        if not request.user or not request.user.is_authenticated:
            return False

        if getattr(request.user, "is_superuser", False):
            return True

        perm_code = getattr(view, "required_permission", None) or self.required_permission
        if not perm_code:
            return True

        branch_id = getattr(request, "branch_id", None)
        return can(request.user, perm_code, branch_id=branch_id)


class CanReadPlatform(PlatformPermission):
    required_permission = "platform:read"


class CanWritePlatform(PlatformPermission):
    required_permission = "platform:write"


class CanManageFinancialPeriods(permissions.BasePermission):
    def has_permission(self, request, view):
        if not request.user or not request.user.is_authenticated:
            return False
        if getattr(request.user, "is_superuser", False):
            return True
        branch_id = getattr(request, "branch_id", None)
        return (
            can(request.user, "finance:close_period", branch_id=branch_id)
            or can(request.user, "platform:write", branch_id=branch_id)
        )


class CanReadUsers(PlatformPermission):
    required_permission = "users:read"


class CanWriteUsers(PlatformPermission):
    required_permission = "users:write"


class CanReadAudit(PlatformPermission):
    required_permission = "audit:read"


class CanReadApprovals(PlatformPermission):
    required_permission = "approvals:read"


class CanWriteApprovals(PlatformPermission):
    required_permission = "approvals:write"


class CanReadIntegrations(PlatformPermission):
    def has_permission(self, request, view):
        if not request.user or not request.user.is_authenticated:
            return False
        if getattr(request.user, "is_superuser", False):
            return True
        branch_id = getattr(request, "branch_id", None)
        return can(request.user, "integrations:read", branch_id=branch_id) or can(request.user, "audit:read", branch_id=branch_id)



class CanReadLoginHistory(permissions.BasePermission):
    """
    Users with 'audit:read' can view all login history.
    Regular users can view their own login history.
    """

    def has_permission(self, request, view):
        if not request.user or not request.user.is_authenticated:
            return False
        return True

    def has_object_permission(self, request, view, obj):
        if getattr(request.user, "is_superuser", False) or can(request.user, "audit:read"):
            return True
        return obj.user_id == request.user.id


class CanManageTaxCodes(PlatformPermission):
    required_permission = "tax:manage"


class CanViewTaxCodeInvoices(permissions.BasePermission):
    """
    Users with tax:manage, billing:read, finance:read, or platform:read
    can view invoices associated with a tax code.
    """

    def has_permission(self, request, view):
        user = request.user
        if not user or not user.is_authenticated:
            return False
        if getattr(user, "is_superuser", False):
            return True
        return (
            can(user, "tax:manage")
            or can(user, "billing:read")
            or can(user, "finance:read")
            or can(user, "platform:read")
        )


