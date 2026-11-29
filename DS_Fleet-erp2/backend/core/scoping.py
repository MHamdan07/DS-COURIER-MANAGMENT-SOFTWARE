from django.apps import apps
from django.db.models import Q, QuerySet
from django.utils import timezone


def get_user_scoped_companies(user) -> list | None:
    """
    Returns the list of company UUIDs that the user is authorized to access.
    Returns None if user is superuser or super_admin (unrestricted access).
    Returns empty list if no active company assignments exist.
    """
    if not user or not user.is_authenticated:
        return []

    from core.permissions import is_super_admin_user
    if is_super_admin_user(user):
        return None

    try:
        UserRoleAssignment = apps.get_model("platform", "UserRoleAssignment")
        now = timezone.now().date()
        assignments = UserRoleAssignment.objects.filter(
            user_id=user.id,
            valid_from__lte=now,
        ).filter(
            Q(valid_to__isnull=True) | Q(valid_to__gte=now)
        )
        c_ids = set(assignments.filter(company_id__isnull=False).values_list("company_id", flat=True))
        return list(c_ids)
    except LookupError:
        return []


def get_user_scoped_branches(user, company_id=None) -> list | None:
    """
    Returns list of branch UUIDs assigned to the user.
    If the user has an assignment with branch_id = None,
    it implies access to all branches (returns None).
    """
    if not user or not user.is_authenticated:
        return []

    from core.permissions import is_super_admin_user
    if is_super_admin_user(user):
        return None

    try:
        UserRoleAssignment = apps.get_model("platform", "UserRoleAssignment")
        now = timezone.now().date()
        qs = UserRoleAssignment.objects.filter(
            user_id=user.id,
            valid_from__lte=now,
        ).filter(
            Q(valid_to__isnull=True) | Q(valid_to__gte=now)
        )
        if company_id:
            qs = qs.filter(company_id=company_id)

        # If any active assignment has branch_id is NULL, full branch access is granted
        if qs.filter(branch_id__isnull=True).exists():
            return None

        return list(qs.filter(branch_id__isnull=False).values_list("branch_id", flat=True).distinct())
    except LookupError:
        return None


def scope_queryset(
    queryset: QuerySet,
    user,
    company_field: str = "company_id",
    branch_field: str = "branch_id",
    allow_null_branch: bool | None = None,
) -> QuerySet:
    """
    Filters a Django queryset to only the companies and branches
    accessible to the acting user. Replaces database-level RLS.
    """
    if not user or not user.is_authenticated:
        return queryset.none()

    if getattr(user, "is_superuser", False):
        return queryset

    # Check model fields (both field names and column attnames like 'company_id')
    available_tokens = set()
    for f in queryset.model._meta.get_fields():
        available_tokens.add(f.name)
        if hasattr(f, "attname"):
            available_tokens.add(f.attname)

    # 1. Company scoping
    first_company_token = company_field.split("__")[0]
    if first_company_token in available_tokens:
        company_ids = get_user_scoped_companies(user)
        if company_ids is not None:
            if not company_ids:
                return queryset.none()
            queryset = queryset.filter(**{f"{company_field}__in": company_ids})

    # 2. Branch scoping
    first_branch_token = branch_field.split("__")[0]
    if first_branch_token in available_tokens:
        branch_ids = get_user_scoped_branches(user)
        if branch_ids is not None:
            is_null_allowed = allow_null_branch
            if is_null_allowed is None:
                is_null_allowed = "owner_branch" in branch_field or branch_field == "branch_id"

            if not branch_ids:
                if is_null_allowed:
                    queryset = queryset.filter(**{f"{branch_field}__isnull": True})
                else:
                    return queryset.none()
            else:
                if is_null_allowed:
                    queryset = queryset.filter(
                        Q(**{f"{branch_field}__in": branch_ids}) | Q(**{f"{branch_field}__isnull": True})
                    )
                else:
                    queryset = queryset.filter(**{f"{branch_field}__in": branch_ids})

    return queryset
