import datetime
from decimal import Decimal
import pytest
from django.db import IntegrityError
from apps.platform.models import Company, Currency, FinancialPeriod, TaxCode, User
from apps.platform.tests.factories import CompanyFactory, CurrencyFactory, UserFactory


@pytest.mark.django_db
def test_currency_uniqueness():
    Currency.objects.create(code="EUR", name="Euro", decimal_places=2)
    with pytest.raises(IntegrityError):
        Currency.objects.create(code="EUR", name="Another Euro", decimal_places=2)


@pytest.mark.django_db
def test_company_fiscal_year_month_constraint():
    curr = CurrencyFactory()
    with pytest.raises(IntegrityError):
        Company.objects.create(
            code="INVALID_FY",
            name="Invalid FY Co",
            base_currency=curr,
            fiscal_year_start_month=13,  # Invalid month > 12
        )


@pytest.mark.django_db
def test_user_soft_delete():
    user = UserFactory()
    user_id = user.id

    assert User.objects.filter(id=user_id).exists()

    # Perform soft delete
    user.soft_delete()
    user.refresh_from_db()

    assert user.deleted_at is not None
    assert not User.objects.filter(id=user_id).exists()
    assert User.all_objects.filter(id=user_id).exists()

    # Restore
    user.restore()
    user.refresh_from_db()
    assert user.deleted_at is None
    assert User.objects.filter(id=user_id).exists()


@pytest.mark.django_db
def test_financial_period_dates_constraint():
    company = CompanyFactory()
    with pytest.raises(IntegrityError):
        FinancialPeriod.objects.create(
            company=company,
            fiscal_year=2026,
            period_no=1,
            start_date=datetime.date(2026, 2, 1),
            end_date=datetime.date(2026, 1, 1),  # Invalid end before start
        )


@pytest.mark.django_db
def test_tax_code_negative_rate_constraint():
    company = CompanyFactory()
    with pytest.raises(IntegrityError):
        TaxCode.objects.create(
            company=company,
            code="NEG",
            name="Negative Tax",
            rate_percent=Decimal("-5.0000"),
            valid_from=datetime.date(2026, 1, 1),
        )
