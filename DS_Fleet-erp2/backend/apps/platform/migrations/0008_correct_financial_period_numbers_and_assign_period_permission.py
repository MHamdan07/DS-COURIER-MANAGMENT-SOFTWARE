from django.db import migrations


def correct_period_numbers_and_assign_permissions(apps, schema_editor):
    FinancialPeriod = apps.get_model("platform", "FinancialPeriod")
    Permission = apps.get_model("platform", "Permission")
    Role = apps.get_model("platform", "Role")
    RolePermission = apps.get_model("platform", "RolePermission")

    # 1. Correct existing financial periods whose period_no does not match start month
    for period in FinancialPeriod.objects.all():
        if period.start_date:
            expected_period_no = period.start_date.month
            if period.period_no != expected_period_no:
                period.period_no = expected_period_no
                period.save(update_fields=["period_no", "updated_at"])

    # 2. Ensure finance:close_period permission exists and assign to finance_manager and super_admin
    perm, _ = Permission.objects.get_or_create(
        code="finance:close_period",
        defaults={"module": "finance", "action": "close_period"},
    )

    for role_code in ["finance_manager", "super_admin"]:
        role = Role.objects.filter(code=role_code).first()
        if role:
            RolePermission.objects.get_or_create(role=role, permission=perm)


def reverse_migration(apps, schema_editor):
    pass


class Migration(migrations.Migration):

    dependencies = [
        ("platform", "0007_remove_user_chk_users_status_alter_user_status_and_more"),
    ]

    operations = [
        migrations.RunPython(
            correct_period_numbers_and_assign_permissions,
            reverse_migration,
        ),
    ]
