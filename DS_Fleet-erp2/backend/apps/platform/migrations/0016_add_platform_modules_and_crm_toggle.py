# Generated for CRM Fix Round 1: platform:modules permission and crm_enabled setting seed

from django.db import migrations


def add_platform_modules_and_crm_toggle(apps, schema_editor):
    Permission = apps.get_model("platform", "Permission")
    Role = apps.get_model("platform", "Role")
    RolePermission = apps.get_model("platform", "RolePermission")
    Setting = apps.get_model("platform", "Setting")

    # 1. Add platform:modules permission
    perm, _ = Permission.objects.get_or_create(
        code="platform:modules",
        defaults={"module": "platform", "action": "modules"},
    )

    # 2. Grant to super_admin only
    super_admin = Role.objects.filter(code="super_admin").first()
    if super_admin and perm:
        RolePermission.objects.get_or_create(role=super_admin, permission=perm)

    # 3. Seed crm_enabled system parameter from settings.CRM_ENABLED
    from django.conf import settings
    init_val = bool(getattr(settings, "CRM_ENABLED", False))
    Setting.objects.get_or_create(
        company=None,
        setting_key="crm_enabled",
        defaults={"setting_value": init_val},
    )


def reverse_platform_modules_and_crm_toggle(apps, schema_editor):
    pass


class Migration(migrations.Migration):

    dependencies = [
        ("platform", "0015_add_crm_audit_actions_and_permissions"),
    ]

    operations = [
        migrations.RunPython(
            add_platform_modules_and_crm_toggle,
            reverse_platform_modules_and_crm_toggle,
        ),
    ]
