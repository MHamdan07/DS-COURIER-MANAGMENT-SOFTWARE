from decimal import Decimal
import factory
from django.utils import timezone

from apps.platform.tests.factories import CompanyFactory
from apps.masterdata.tests.factories import VehicleFactory
from apps.operations.tests.factories import TripFactory
from apps.platform.models import FinancialPeriod
from apps.analytics.models import (
    KPIDefinition,
    KPIUnit,
    Target,
    TargetScopeType,
    TripMetrics,
    VehiclePeriodMetrics,
)


class FinancialPeriodFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = FinancialPeriod

    company = factory.SubFactory(CompanyFactory)
    fiscal_year = 2026
    period_no = factory.Sequence(lambda n: (n % 12) + 1)
    start_date = factory.LazyAttribute(
        lambda o: timezone.datetime(o.fiscal_year, o.period_no, 1).date()
    )
    end_date = factory.LazyAttribute(
        lambda o: (
            timezone.datetime(o.fiscal_year, o.period_no + 1, 1).date()
            - timezone.timedelta(days=1)
            if o.period_no < 12
            else timezone.datetime(o.fiscal_year, 12, 31).date()
        )
    )
    status = "open"


class KPIDefinitionFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = KPIDefinition

    code = factory.Sequence(lambda n: f"kpi_{n}")
    name = factory.Sequence(lambda n: f"KPI Name {n}")
    unit = KPIUnit.CURRENCY
    description = "Test KPI Definition"


class TargetFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = Target

    company = factory.SubFactory(CompanyFactory)
    kpi_definition = factory.SubFactory(KPIDefinitionFactory)
    scope_type = TargetScopeType.COMPANY
    scope_id = factory.LazyAttribute(lambda o: o.company.id)
    financial_period = factory.LazyAttribute(lambda o: FinancialPeriodFactory(company=o.company))
    target_value = Decimal("100000.0000")


class VehiclePeriodMetricsFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = VehiclePeriodMetrics

    company = factory.SubFactory(CompanyFactory)
    vehicle = factory.LazyAttribute(lambda o: VehicleFactory(company=o.company))
    financial_period = factory.LazyAttribute(lambda o: FinancialPeriodFactory(company=o.company))
    km_driven = Decimal("1500.0")
    trip_count = 10
    active_days = 8
    trip_revenue = Decimal("25000.00")
    contract_revenue = Decimal("15000.00")
    rental_revenue = Decimal("0.00")
    additional_charges = Decimal("1200.00")
    fuel_cost = Decimal("8500.00")
    fuel_litres = Decimal("2800.000")
    driver_cost = Decimal("2000.00")
    maintenance_cost = Decimal("1500.00")
    parts_cost = Decimal("800.00")
    tyre_cost = Decimal("600.00")
    repair_cost = Decimal("500.00")
    toll_cost = Decimal("400.00")
    other_operating_cost = Decimal("700.00")
    allocated_overheads = Decimal("1000.00")
    refreshed_at = factory.LazyFunction(timezone.now)


class TripMetricsFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = TripMetrics

    trip = factory.SubFactory(TripFactory)
    revenue = Decimal("5000.00")
    fuel_cost = Decimal("1200.00")
    expense_cost = Decimal("400.00")
    allocated_cost = Decimal("250.00")
    distance_km = Decimal("450.0")
    refreshed_at = factory.LazyFunction(timezone.now)
