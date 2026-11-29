import uuid
from apps.platform.models import Company, Branch, UserRoleAssignment


def get_user_company(user) -> Company | None:
    """
    Returns the acting user's company:
    1. Active UserRoleAssignment's company.
    2. User's department's company.
    3. Attached user.company / user.company_id attribute (e.g. test setups).
    4. Fallback to tenant HQ company ('HQ'). Never random Company.objects.first().
    """
    if not user or not getattr(user, "is_authenticated", False):
        return Company.objects.filter(code__iexact="HQ").first()

    # Explicit company on user object (common in mock/test requests)
    if hasattr(user, "company") and user.company:
        return user.company
    if hasattr(user, "company_id") and user.company_id:
        comp = Company.objects.filter(id=user.company_id).first()
        if comp:
            return comp

    # Active role assignment
    ura = UserRoleAssignment.objects.filter(user_id=user.id).select_related("company").first()
    if ura and ura.company:
        return ura.company

    # Department company
    if getattr(user, "department", None) and user.department.company:
        return user.department.company

    # Scoped company fallback
    return Company.objects.filter(code__iexact="HQ").first()


def get_user_branch(user, company=None) -> Branch | None:
    """
    Returns the acting user's home branch (HQ by default):
    1. Role assignment branch matching company.
    2. Attached user.branch attribute.
    3. Head Office ('HQ') branch for company.
    """
    if not company and user:
        company = get_user_company(user)

    if user and getattr(user, "is_authenticated", False):
        ura = (
            UserRoleAssignment.objects.filter(user_id=user.id, branch__isnull=False)
            .select_related("branch")
            .first()
        )
        if ura and ura.branch:
            if not company or ura.branch.company_id == company.id:
                return ura.branch

        if hasattr(user, "branch") and user.branch:
            if not company or user.branch.company_id == company.id:
                return user.branch

    if company:
        hq_branch = Branch.objects.filter(company=company, code__iexact="HQ").first()
        if hq_branch:
            return hq_branch
        return Branch.objects.filter(company=company).first()

    return None


def parse_dubai_datetime(dt_val):
    """
    Parses a date-time string or datetime object, ensuring it is interpreted in
    Asia/Karachi (PKT, UTC+5) if naive, and returned as a timezone-aware UTC datetime.
    """
    if not dt_val:
        return None
    import datetime
    from zoneinfo import ZoneInfo
    from django.utils import timezone

    pkt_tz = ZoneInfo("Asia/Karachi")

    if isinstance(dt_val, str):
        val = dt_val.strip()
        # Handle trailing Z
        if val.endswith("Z"):
            try:
                parsed = datetime.datetime.fromisoformat(val[:-1] + "+00:00")
                return parsed
            except ValueError:
                pass
        try:
            parsed = datetime.datetime.fromisoformat(val)
        except ValueError:
            return None

        if timezone.is_naive(parsed):
            # Interpret wall-clock time in Asia/Karachi
            parsed = parsed.replace(tzinfo=pkt_tz)
        return parsed.astimezone(datetime.timezone.utc)

    if isinstance(dt_val, datetime.datetime):
        if timezone.is_naive(dt_val):
            dt_val = dt_val.replace(tzinfo=pkt_tz)
        return dt_val.astimezone(datetime.timezone.utc)

    return dt_val
