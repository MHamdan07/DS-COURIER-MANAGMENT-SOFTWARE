from typing import Any
import uuid
from apps.platform.models import Setting


def get_setting(setting_key: str, company_id: uuid.UUID | None = None) -> Any:
    """
    Returns setting value, prioritizing company-level override
    and falling back to global setting (company_id is NULL).
    """
    if company_id:
        company_setting = Setting.objects.filter(
            company_id=company_id, setting_key=setting_key
        ).first()
        if company_setting:
            return company_setting.setting_value

    global_setting = Setting.objects.filter(
        company_id__isnull=True, setting_key=setting_key
    ).first()
    if global_setting:
        return global_setting.setting_value

    return None


def set_setting(
    setting_key: str,
    setting_value: Any,
    company_id: uuid.UUID | None = None,
) -> Setting:
    """
    Sets or updates a setting value.
    """
    setting, _ = Setting.objects.update_or_create(
        company_id=company_id,
        setting_key=setting_key,
        defaults={"setting_value": setting_value},
    )
    return setting


def is_crm_enabled() -> bool:
    """
    Returns True if CRM module is enabled in system settings (database) or env fallback.
    If django settings explicitly disables CRM (settings.CRM_ENABLED is False), respect that.
    Otherwise, the DB value is the source of truth if present, falling back to settings.CRM_ENABLED.
    """
    from django.conf import settings
    if hasattr(settings, "CRM_ENABLED") and settings.CRM_ENABLED is False:
        return False
    val = get_setting("crm_enabled")
    if val is not None:
        return bool(val)
    return bool(getattr(settings, "CRM_ENABLED", False))


def is_first_login_password_change_required() -> bool:
    """
    Returns True if 'Require password change on first login' is enabled (default True).
    """
    val = get_setting("require_password_change_on_first_login")
    if val is not None:
        return bool(val)
    return True
