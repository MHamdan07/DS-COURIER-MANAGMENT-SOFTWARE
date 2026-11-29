from decimal import Decimal
import uuid
import pytest
from django.core.exceptions import ValidationError
from django.db import IntegrityError
from django.test import TestCase

from apps.platform.tests.factories import BranchFactory, CompanyFactory
from apps.masterdata.tests.factories import (
    CustomerFactory,
    DriverFactory,
    RouteFactory,
    VehicleFactory,
)
from apps.operations.tests.factories import TripFactory
from apps.analytics.models import (
    KPIDefinition,
    KPIUnit,
    Target,
    TargetScopeType,
    TripMetrics,
    VehiclePeriodMetrics,
)
from apps.analytics.tests.factories import (
    FinancialPeriodFactory,
    KPIDefinitionFactory,
    TargetFactory,
    VehiclePeriodMetricsFactory,
)


@pytest.mark.django_db
class TestAnalyticsModels(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.company = CompanyFactory()
        cls.period = FinancialPeriodFactory(company=cls.company, fiscal_year=2026, period_no=1)
        cls.kpi = KPIDefinitionFactory(code="test_revenue", name="Test Revenue", unit=KPIUnit.CURRENCY)

    def test_kpi_definition_creation_and_uniqueness(self):
        kpi = KPIDefinition.objects.create(
            code="test_profit",
            name="Test Profit",
            unit=KPIUnit.CURRENCY,
            description="Profit metric",
        )
        assert kpi.code == "test_profit"

        with pytest.raises(IntegrityError):
            KPIDefinition.objects.create(
                code="test_profit",
                name="Duplicate Code",
                unit=KPIUnit.CURRENCY,
                description="Duplicate",
            )

    def test_target_creation_and_scope_validation(self):
        # Valid company target
        target = Target(
            company=self.company,
            kpi_definition=self.kpi,
            scope_type=TargetScopeType.COMPANY,
            scope_id=self.company.id,
            financial_period=self.period,
            target_value=Decimal("500000.0000"),
        )
        target.full_clean()
        target.save()
        assert target.id is not None

        # Invalid scope_id for company
        bad_company_target = Target(
            company=self.company,
            kpi_definition=self.kpi,
            scope_type=TargetScopeType.COMPANY,
            scope_id=uuid.uuid4(),
            financial_period=self.period,
            target_value=Decimal("500000.0000"),
        )
        with pytest.raises(ValidationError):
            bad_company_target.full_clean()

        # Branch scope
        branch = BranchFactory(company=self.company)
        branch_target = Target(
            company=self.company,
            kpi_definition=self.kpi,
            scope_type=TargetScopeType.BRANCH,
            scope_id=branch.id,
            financial_period=self.period,
            target_value=Decimal("200000.0000"),
        )
        branch_target.full_clean()
        branch_target.save()

        # Foreign company branch should fail
        other_comp = CompanyFactory()
        other_branch = BranchFactory(company=other_comp)
        foreign_branch_target = Target(
            company=self.company,
            kpi_definition=self.kpi,
            scope_type=TargetScopeType.BRANCH,
            scope_id=other_branch.id,
            financial_period=self.period,
            target_value=Decimal("200000.0000"),
        )
        with pytest.raises(ValidationError):
            foreign_branch_target.full_clean()

    def test_target_financial_period_company_match(self):
        other_comp = CompanyFactory()
        other_period = FinancialPeriodFactory(company=other_comp, fiscal_year=2026, period_no=2)

        mismatched = Target(
            company=self.company,
            kpi_definition=self.kpi,
            scope_type=TargetScopeType.COMPANY,
            scope_id=self.company.id,
            financial_period=other_period,
            target_value=Decimal("10000.0000"),
        )
        with pytest.raises(ValidationError):
            mismatched.full_clean()

    def test_target_unique_constraint(self):
        TargetFactory(
            company=self.company,
            kpi_definition=self.kpi,
            scope_type=TargetScopeType.COMPANY,
            scope_id=self.company.id,
            financial_period=self.period,
            target_value=Decimal("10000.0000"),
        )
        with pytest.raises(IntegrityError):
            TargetFactory(
                company=self.company,
                kpi_definition=self.kpi,
                scope_type=TargetScopeType.COMPANY,
                scope_id=self.company.id,
                financial_period=self.period,
                target_value=Decimal("20000.0000"),
            )

    def test_vehicle_period_metrics_unique_constraint(self):
        vehicle = VehicleFactory(company=self.company)
        vpm = VehiclePeriodMetricsFactory(
            company=self.company,
            vehicle=vehicle,
            financial_period=self.period,
        )
        assert vpm.id is not None

        with pytest.raises(IntegrityError):
            VehiclePeriodMetricsFactory(
                company=self.company,
                vehicle=vehicle,
                financial_period=self.period,
            )

    def test_trip_metrics_generated_profit_field(self):
        trip = TripFactory(company=self.company)
        tm = TripMetrics.objects.create(
            trip=trip,
            revenue=Decimal("10000.00"),
            fuel_cost=Decimal("2000.00"),
            expense_cost=Decimal("1500.00"),
            allocated_cost=Decimal("500.00"),
            distance_km=Decimal("300.0"),
        )
        tm.refresh_from_db()
        # 10000 - 2000 - 1500 - 500 = 6000
        assert tm.profit == Decimal("6000.00")
