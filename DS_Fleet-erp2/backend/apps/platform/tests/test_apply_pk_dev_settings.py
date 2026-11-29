from unittest.mock import patch
from pathlib import Path
import pytest
from django.core.management import call_command
from apps.platform.models import AuditLog, Company, Currency, Setting
from apps.platform.tests.factories import CompanyFactory, CurrencyFactory


@pytest.mark.django_db
def test_apply_pk_dev_settings_dry_run():
    aed = CurrencyFactory(code="AED")
    comp, _ = Company.objects.get_or_create(
        code="HQ",
        defaults={
            "name": "HQ Logistics LLC",
            "base_currency": aed,
            "fiscal_year_start_month": 1,
        },
    )
    comp.base_currency = aed
    comp.save(update_fields=["base_currency"])

    s_curr, _ = Setting.objects.update_or_create(
        company=None, setting_key="currency_code", defaults={"setting_value": "AED"}
    )
    s_tz, _ = Setting.objects.update_or_create(
        company=None, setting_key="timezone", defaults={"setting_value": "Asia/Dubai"}
    )

    call_command("apply_pk_dev_settings")

    s_curr.refresh_from_db()
    s_tz.refresh_from_db()
    comp.refresh_from_db()

    assert s_curr.setting_value == "AED"
    assert s_tz.setting_value == "Asia/Dubai"
    assert comp.base_currency.code == "AED"


@pytest.mark.django_db
@patch("apps.platform.management.commands.apply_pk_dev_settings.create_dev_backup")
def test_apply_pk_dev_settings_execute(mock_backup, tmp_path):
    mock_backup.return_value = tmp_path / "mock_backup.dump"
    (tmp_path / "mock_backup.dump").write_bytes(b"dummy")

    aed = CurrencyFactory(code="AED")
    comp, _ = Company.objects.get_or_create(
        code="HQ",
        defaults={
            "name": "HQ Logistics LLC",
            "base_currency": aed,
            "fiscal_year_start_month": 1,
        },
    )
    comp.base_currency = aed
    comp.save(update_fields=["base_currency"])

    s_curr, _ = Setting.objects.update_or_create(
        company=None, setting_key="currency_code", defaults={"setting_value": "AED"}
    )
    s_tz, _ = Setting.objects.update_or_create(
        company=None, setting_key="timezone", defaults={"setting_value": "Asia/Dubai"}
    )

    call_command("apply_pk_dev_settings", execute=True)

    s_curr.refresh_from_db()
    s_tz.refresh_from_db()
    comp.refresh_from_db()

    assert s_curr.setting_value == "PKR"
    assert s_tz.setting_value == "Asia/Karachi"
    assert comp.base_currency.code == "PKR"

    # Check AuditLogs
    logs = AuditLog.objects.filter(action="update")
    assert logs.filter(entity_type="Setting", entity_id=s_curr.id).exists()
    assert logs.filter(entity_type="Setting", entity_id=s_tz.id).exists()
    assert logs.filter(entity_type="Company", entity_id=comp.id).exists()
