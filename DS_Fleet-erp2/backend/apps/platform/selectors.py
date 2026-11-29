import uuid
from django.db.models import Q, QuerySet
from django.utils import timezone
from apps.platform.models import (
    AuditLog,
    Company,
    LoginHistory,
    Notification,
    RolePermission,
    User,
    UserRoleAssignment,
)


def get_user_profile(user_id: uuid.UUID) -> User | None:
    return (
        User.objects.filter(id=user_id, deleted_at__isnull=True)
        .select_related("department", "department__company")
        .first()
    )


def get_user_active_role_assignments(user_id: uuid.UUID) -> QuerySet[UserRoleAssignment]:
    now = timezone.now().date()
    return (
        UserRoleAssignment.objects.filter(
            user_id=user_id,
            valid_from__lte=now,
        )
        .filter(
            Q(valid_to__isnull=True) | Q(valid_to__gte=now)
        )
        .select_related("role", "company", "branch", "department")
    )


def get_user_permissions(user_id: uuid.UUID) -> set[str]:
    from core.permissions import user_is_signatory
    from apps.platform.models import Permission

    # Check superuser or super_admin role
    user = User.objects.filter(id=user_id).first()
    assignments = get_user_active_role_assignments(user_id)
    is_super = getattr(user, "is_superuser", False) or assignments.filter(role__code="super_admin").exists()

    if is_super:
        return set(Permission.objects.values_list("code", flat=True))

    role_ids = list(assignments.values_list("role_id", flat=True))
    perms = set(
        RolePermission.objects.filter(role_id__in=role_ids)
        .values_list("permission__code", flat=True)
        .distinct()
    )

    # Permission aliases
    if "costs:allocate" in perms:
        perms.add("cost_allocation:execute")
    if "cost_allocation:execute" in perms:
        perms.add("costs:allocate")

    # If user is a signatory on any active approval rule or pending approval request,
    # grant approvals:read and approvals:write
    if user_is_signatory(user_id, role_ids=role_ids):
        perms.add("approvals:read")
        perms.add("approvals:write")

    return perms



def get_user_companies(user_id: uuid.UUID) -> QuerySet[Company]:
    user = User.objects.filter(id=user_id).first()
    assignments = get_user_active_role_assignments(user_id)
    is_super = getattr(user, "is_superuser", False) or assignments.filter(role__code="super_admin").exists()
    if is_super:
        return Company.objects.filter(status="active").order_by("code")
    company_ids = set(assignments.filter(company_id__isnull=False).values_list("company_id", flat=True))
    return Company.objects.filter(id__in=company_ids, status="active").order_by("code")


def list_audit_logs(
    company_id: uuid.UUID | None = None,
    entity_type: str | None = None,
    entity_id: uuid.UUID | None = None,
    action: str | None = None,
) -> QuerySet[AuditLog]:
    qs = AuditLog.objects.all().select_related("company", "branch", "user")
    if company_id:
        qs = qs.filter(company_id=company_id)
    if entity_type:
        qs = qs.filter(entity_type=entity_type)
    if entity_id:
        qs = qs.filter(entity_id=entity_id)
    if action:
        qs = qs.filter(action=action)
    return qs


def list_login_history(user_id: uuid.UUID | None = None) -> QuerySet[LoginHistory]:
    qs = LoginHistory.objects.all().select_related("user")
    if user_id:
        qs = qs.filter(user_id=user_id)
    return qs.order_by("-created_at")


def list_notifications(
    user_id: uuid.UUID, unread_only: bool = False
) -> QuerySet[Notification]:
    qs = Notification.objects.filter(user_id=user_id).select_related("alert_type")
    if unread_only:
        qs = qs.filter(read_at__isnull=True)
    return qs
