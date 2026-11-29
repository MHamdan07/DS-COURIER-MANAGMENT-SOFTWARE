import uuid
from django.apps import apps
from django.db.models import Q
from django.utils import timezone
from rest_framework import permissions


def is_super_admin_user(user) -> bool:
    if not user or not user.is_authenticated:
        return False
    if getattr(user, "is_superuser", False):
        return True
    try:
        UserRoleAssignment = apps.get_model("platform", "UserRoleAssignment")
        now = timezone.now().date()
        return UserRoleAssignment.objects.filter(
            user_id=user.id,
            valid_from__lte=now,
            role__code="super_admin",
        ).filter(
            Q(valid_to__isnull=True) | Q(valid_to__gte=now)
        ).exists()
    except Exception:
        return False


def can(user, permission_code: str, branch_id: uuid.UUID | None = None) -> bool:
    """
    Checks if a user has a specific permission (e.g. 'operations:approve_rrr')
    optionally scoped to a specific branch.

    Resolution logic:
    1. Superusers or users holding 'super_admin' role have all permissions.
    2. Check active user_role_assignments within validity date range.
    3. If assignment branch_id is NULL, it grants access across all branches of that company.
    4. Otherwise, assignment branch_id must match the requested branch_id.
    5. Support permission aliases (e.g. 'costs:allocate' <-> 'cost_allocation:execute').
    6. Dynamically grant approval permissions if user is a designated approver/signatory.
    """
    if not user or not user.is_authenticated:
        return False

    if getattr(user, "is_superuser", False):
        return True

    try:
        UserRoleAssignment = apps.get_model("platform", "UserRoleAssignment")
        RolePermission = apps.get_model("platform", "RolePermission")
    except LookupError:
        # Platform models not yet migrated in Stage 0
        return True if getattr(user, "is_staff", False) else False

    now = timezone.now().date()

    # Query active role assignments
    assignments = UserRoleAssignment.objects.filter(
        user_id=user.id,
        valid_from__lte=now,
    ).filter(
        Q(valid_to__isnull=True) | Q(valid_to__gte=now)
    )

    if branch_id is not None:
        assignments = assignments.filter(
            Q(branch_id__isnull=True) | Q(branch_id=branch_id)
        )

    # super_admin role has all permissions
    if assignments.filter(role__code="super_admin").exists():
        return True

    role_ids = list(assignments.values_list("role_id", flat=True))
    if not role_ids:
        return False

    # Check permission codes including known aliases
    codes_to_check = [permission_code]
    if permission_code == "costs:allocate":
        codes_to_check.append("cost_allocation:execute")
    elif permission_code == "cost_allocation:execute":
        codes_to_check.append("costs:allocate")
    elif permission_code == "invoices:read":
        codes_to_check.append("billing:read")
    elif permission_code == "billing:read":
        codes_to_check.append("invoices:read")

    has_perm = RolePermission.objects.filter(
        role_id__in=role_ids,
        permission__code__in=codes_to_check,
    ).exists()

    if has_perm:
        return True

    # If checking approvals:read or approvals:write, grant if user is an active signatory
    if permission_code in ["approvals:read", "approvals:write"]:
        if user_is_signatory(user.id, role_ids=role_ids, branch_id=branch_id):
            return True

    # Default write/read permissions for assets for super_admin and finance_manager
    if permission_code in ["assets:read", "assets:write"]:
        if assignments.filter(role__code__in=["finance_manager", "super_admin"]).exists():
            return True

    # Default permission for tax:manage for super_admin and finance_manager
    if permission_code == "tax:manage":
        if assignments.filter(role__code__in=["finance_manager", "super_admin"]).exists():
            return True

    return False



def user_is_signatory(user_id: uuid.UUID, role_ids=None, branch_id: uuid.UUID | None = None) -> bool:
    """
    Checks if a user holds an approver role on an active ApprovalRule
    or is a signatory on any currently pending ApprovalRequest.
    """
    try:
        ApprovalRule = apps.get_model("platform", "ApprovalRule")
        ApprovalRequest = apps.get_model("platform", "ApprovalRequest")
        UserRoleAssignment = apps.get_model("platform", "UserRoleAssignment")
    except LookupError:
        return False

    now = timezone.now().date()
    if role_ids is None:
        assignments = UserRoleAssignment.objects.filter(
            user_id=user_id,
            valid_from__lte=now,
        ).filter(
            Q(valid_to__isnull=True) | Q(valid_to__gte=now)
        )
        if branch_id is not None:
            assignments = assignments.filter(
                Q(branch_id__isnull=True) | Q(branch_id=branch_id)
            )
        role_ids = list(assignments.values_list("role_id", flat=True))

    if not role_ids:
        return False

    # Check 1: User holds an approver_role on any active approval rule
    rule_qs = ApprovalRule.objects.filter(approver_role_id__in=role_ids, status="active")
    if rule_qs.exists():
        return True

    # Check 2: User is an authorized approver for any pending approval request
    pending_reqs = ApprovalRequest.objects.filter(status="pending").exclude(requested_by_id=user_id)
    for req in pending_reqs:
        rule = (
            ApprovalRule.objects.filter(
                company_id=req.company_id,
                document_type=req.document_type,
                status="active",
                min_amount__lte=req.amount,
                level=req.current_level,
            )
            .filter(Q(max_amount__isnull=True) | Q(max_amount__gte=req.amount))
            .first()
        )
        if rule and rule.approver_role_id in role_ids:
            if rule.approver_scope == "same_branch" and req.branch_id is not None:
                has_branch = UserRoleAssignment.objects.filter(
                    user_id=user_id,
                    role_id=rule.approver_role_id,
                    company_id=req.company_id,
                    valid_from__lte=now,
                ).filter(
                    Q(valid_to__isnull=True) | Q(valid_to__gte=now)
                ).filter(
                    Q(branch_id__isnull=True) | Q(branch_id=req.branch_id)
                ).exists()
                if has_branch:
                    return True
            else:
                return True

    return False


def is_user_signatory_for_document(user, document_type: str, document_id) -> bool:
    """
    Checks if user is an authorized signatory on a pending approval request for a specific document.
    """
    if not user or not user.is_authenticated:
        return False
    if getattr(user, "is_superuser", False):
        return True

    try:
        ApprovalRequest = apps.get_model("platform", "ApprovalRequest")
        ApprovalRule = apps.get_model("platform", "ApprovalRule")
        UserRoleAssignment = apps.get_model("platform", "UserRoleAssignment")
    except LookupError:
        return False

    req = ApprovalRequest.objects.filter(
        document_type=document_type,
        document_id=document_id,
        status="pending",
    ).first()
    if not req:
        return False

    # Maker != Checker rule: requester cannot approve
    if str(user.id) == str(req.requested_by_id):
        return False

    rule = (
        ApprovalRule.objects.filter(
            company_id=req.company_id,
            document_type=req.document_type,
            status="active",
            min_amount__lte=req.amount,
            level=req.current_level,
        )
        .filter(Q(max_amount__isnull=True) | Q(max_amount__gte=req.amount))
        .first()
    )
    if not rule:
        return False

    now = timezone.now().date()
    ura_qs = UserRoleAssignment.objects.filter(
        user_id=user.id,
        role_id=rule.approver_role_id,
        company_id=req.company_id,
        valid_from__lte=now,
    ).filter(
        Q(valid_to__isnull=True) | Q(valid_to__gte=now)
    )
    if rule.approver_scope == "same_branch" and req.branch_id is not None:
        ura_qs = ura_qs.filter(
            Q(branch_id__isnull=True) | Q(branch_id=req.branch_id)
        )
    return ura_qs.exists()


def check_maker_checker(actor_id: uuid.UUID, creator_id: uuid.UUID | None) -> None:
    """
    Enforces Maker != Checker rule in the approval engine.
    Raises PermissionDenied if the user who submitted/created the record attempts to approve it.
    """
    from .exceptions import PermissionDeniedError

    if creator_id and str(actor_id) == str(creator_id):
        raise PermissionDeniedError(
            detail="Maker-Checker violation: The user who created or submitted the record cannot approve it.",
            code="MAKER_CHECKER_VIOLATION",
        )


class HasPermissionCode(permissions.BasePermission):
    """
    DRF permission class that checks for a specific permission code.
    """

    def __init__(self, permission_code: str):
        self.permission_code = permission_code

    def has_permission(self, request, view):
        branch_id = getattr(request, "branch_id", None)
        return can(request.user, self.permission_code, branch_id=branch_id)

