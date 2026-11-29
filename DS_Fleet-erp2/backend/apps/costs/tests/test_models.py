from decimal import Decimal
import pytest
from django.db import IntegrityError
from django.utils import timezone
from apps.platform.tests.factories import CompanyFactory, BranchFactory
from apps.masterdata.tests.factories import DriverFactory, VehicleFactory
from apps.platform.models import FinancialPeriod
from apps.costs.models import (
    AllocationBasis,
    AllocationSourceType,
    CostAllocation,
    DriverAdvance,
    Expense,
    ExpenseCategory,
    ExpensePolicy,
    FuelSensorReading,
    FuelSensorReadingType,
    FuelTransaction,
    Incentive,
    PolicyAppliesTo,
)
from apps.costs.tests.factories import (
    ExpenseCategoryFactory,
    FuelTransactionFactory,
)


@pytest.mark.django_db
class TestCostModels:
    def test_fuel_transaction_generated_total_cost(self):
        company = CompanyFactory()
        branch = BranchFactory(company=company)
        vehicle = VehicleFactory(company=company)

        fuel = FuelTransaction.objects.create(
            company=company,
            branch=branch,
            fuel_no="TEST-FUEL-0001",
            transacted_at=timezone.now(),
            vehicle=vehicle,
            litres=Decimal("150.500"),
            rate_per_litre=Decimal("3.4560"),
            fuel_type="diesel",
        )
        fuel.refresh_from_db()
        expected = round(Decimal("150.500") * Decimal("3.4560"), 2)
        assert fuel.total_cost == expected

    def test_fuel_sensor_reading_unique_constraint(self):
        company = CompanyFactory()
        vehicle = VehicleFactory(company=company)
        now = timezone.now()

        FuelSensorReading.objects.create(
            vehicle=vehicle,
            recorded_at=now,
            reading_type=FuelSensorReadingType.LEVEL,
            fuel_level_litres=Decimal("100"),
        )
        with pytest.raises(IntegrityError):
            FuelSensorReading.objects.create(
                vehicle=vehicle,
                recorded_at=now,
                reading_type=FuelSensorReadingType.LEVEL,
                fuel_level_litres=Decimal("120"),
            )

    def test_expense_category_unique_code_per_company(self):
        company = CompanyFactory()
        ExpenseCategory.objects.create(
            company=company,
            code="tolls",
            name="Toll Charges",
        )
        with pytest.raises(IntegrityError):
            ExpenseCategory.objects.create(
                company=company,
                code="tolls",
                name="Duplicate Toll",
            )

    def test_expense_policy_threshold_check(self):
        cat = ExpenseCategoryFactory()
        # Missing both limit_amount and unusual_amount_threshold should fail check constraint
        with pytest.raises(IntegrityError):
            ExpensePolicy.objects.create(
                company=cat.company,
                expense_category=cat,
                applies_to=PolicyAppliesTo.TRIP,
                limit_amount=None,
                unusual_amount_threshold=None,
            )

    def test_cost_allocation_source_type_constraint(self):
        company = CompanyFactory()
        period = FinancialPeriod.objects.create(
            company=company,
            fiscal_year=2026,
            period_no=1,
            start_date=timezone.now().date(),
            end_date=timezone.now().date(),
            status="open",
        )
        vehicle = VehicleFactory(company=company)

        # Overhead with a source_id should fail
        with pytest.raises(IntegrityError):
            CostAllocation.objects.create(
                company=company,
                financial_period=period,
                source_type=AllocationSourceType.OVERHEAD,
                source_id=company.id,  # Invalid for overhead
                vehicle=vehicle,
                amount=Decimal("100.00"),
                basis=AllocationBasis.FIXED,
            )
