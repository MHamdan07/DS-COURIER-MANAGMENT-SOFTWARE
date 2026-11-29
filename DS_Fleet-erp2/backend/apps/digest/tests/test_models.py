import pytest
from django.core.exceptions import ValidationError
from apps.platform.tests.factories import CompanyFactory
from apps.platform.models import Role
from apps.digest.models import DigestSettings


@pytest.mark.django_db
def test_valid_digest_settings_clean():
    """Valid DigestSettings passes clean() validation."""
    company = CompanyFactory()
    Role.objects.get_or_create(code="branch_manager", defaults={"name": "Branch Manager"})
    settings = DigestSettings(
        company=company,
        unavailable_feature_types={"expense_missing_receipt": "Receipt upload not available yet"},
        recipient_roles=["branch_manager"],
    )
    # Should not raise
    settings.clean()


@pytest.mark.django_db
def test_invalid_exception_type_rejected():
    """An invalid exception type key raises ValidationError."""
    company = CompanyFactory()
    settings = DigestSettings(
        company=company,
        unavailable_feature_types={"invalid_fake_type": "Some label"},
    )
    with pytest.raises(ValidationError) as exc_info:
        settings.clean()
    assert "unavailable_feature_types" in exc_info.value.message_dict
    assert "not a valid ExceptionType" in exc_info.value.message_dict["unavailable_feature_types"][0]


@pytest.mark.django_db
def test_empty_or_too_long_label_rejected():
    """Empty label or label exceeding 100 characters raises ValidationError."""
    company = CompanyFactory()

    # Empty label
    s1 = DigestSettings(
        company=company,
        unavailable_feature_types={"expense_missing_receipt": "   "},
    )
    with pytest.raises(ValidationError) as exc_info:
        s1.clean()
    assert "unavailable_feature_types" in exc_info.value.message_dict
    assert "cannot be empty" in exc_info.value.message_dict["unavailable_feature_types"][0]

    # Too long label (>100 chars)
    s2 = DigestSettings(
        company=company,
        unavailable_feature_types={"expense_missing_receipt": "A" * 101},
    )
    with pytest.raises(ValidationError) as exc_info:
        s2.clean()
    assert "unavailable_feature_types" in exc_info.value.message_dict
    assert "exceeds 100 characters" in exc_info.value.message_dict["unavailable_feature_types"][0]


@pytest.mark.django_db
def test_invalid_role_code_rejected():
    """A role code that does not exist in the Role table raises ValidationError."""
    company = CompanyFactory()
    settings = DigestSettings(
        company=company,
        recipient_roles=["non_existent_role_xyz"],
    )
    with pytest.raises(ValidationError) as exc_info:
        settings.clean()
    assert "recipient_roles" in exc_info.value.message_dict
    assert "does not exist" in exc_info.value.message_dict["recipient_roles"][0]

