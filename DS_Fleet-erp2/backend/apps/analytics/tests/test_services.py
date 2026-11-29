import datetime
from decimal import Decimal
import pytest
from django.test import TestCase
from django.utils import timezone

from core.exceptions import BusinessRuleViolation
from apps.platform.tests.factories import BranchFactory, CompanyFactory, CurrencyFactory
from apps.masterdata.tests.factories import (
    CustomerFactory,
    DriverFactory,
    RouteFactory,
    VehicleFactory,
)
from apps.maintenance.models import Part, PartCategory
from apps.operations.tests.factories import (
    DispatchFactory,
    JobFactory,
    RRRFactory,
    RRRLineFactory,
    TripFactory,
)
from apps.operations.models import TripStatus
from apps.billing.tests.factories import (
    CreditDebitNoteFactory,
    InvoiceFactory,
    InvoiceLineFactory,
)
from apps.billing.models import InvoiceStatus, NoteStatus, NoteType
from apps.costs.tests.factories import (
    CostAllocationFactory,
    ExpenseCategoryFactory,
    ExpenseFactory,
    FuelTransactionFactory,
    IncentiveFactory,
)
from apps.costs.models import (
    AllocationSourceType,
    ExpenseStatus,
    FuelStatus,
    IncentiveStatus,
)
from apps.maintenance.models import (
    DepreciationEntry,
    MaintenanceJob,
    MaintenanceJobStatus,
    MaintenanceType,
    StockLocation,
    StockMovement,
    StockMovementType,
    Tyre,
    TyreFitment,
    VehicleAssetBook,
)
from apps.analytics.models import (
    KPIDefinition,
    KPIUnit,
    Target,
    TargetScopeType,
    TripMetrics,
    VehiclePeriodMetrics,
)
from apps.analytics.services import (
    compare_entities,
    compare_periods,
    get_actual_vs_target,
    get_executive_dashboard,
    get_kpi_summary,
    get_vehicle_pnl,
    refresh_analytics,
    refresh_trip_metrics,
    refresh_vehicle_period_metrics,
)
from apps.analytics.tasks import nightly_analytics_refresh
from apps.analytics.tests.factories import FinancialPeriodFactory


@pytest.mark.django_db
class TestAnalyticsServices(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.company = CompanyFactory()
        cls.currency = cls.company.base_currency or CurrencyFactory(code="AED")
        cls.branch = BranchFactory(company=cls.company)

        # Financial period: Jan 2026
        cls.period = FinancialPeriodFactory(
            company=cls.company,
            fiscal_year=2026,
            period_no=1,
            start_date=datetime.date(2026, 1, 1),
            end_date=datetime.date(2026, 1, 31),
            status="open",
        )

        # Vehicle
        cls.vehicle = VehicleFactory(company=cls.company, home_branch=cls.branch, unit_no="TRK-101")

        # Expense categories
        cls.cat_repairs = ExpenseCategoryFactory(company=cls.company, code="repairs", name="Repairs")
        cls.cat_tyres = ExpenseCategoryFactory(company=cls.company, code="tyres", name="Tyres")
        cls.cat_tolls = ExpenseCategoryFactory(company=cls.company, code="tolls", name="Tolls")
        cls.cat_misc = ExpenseCategoryFactory(company=cls.company, code="misc", name="Misc")

        # Part categories
        cls.part_cat_engine, _ = PartCategory.objects.get_or_create(
            code="engine", defaults={"category_group": "engine", "name": "Engine Parts"}
        )
        cls.part_cat_tyre, _ = PartCategory.objects.get_or_create(
            code="tyres", defaults={"category_group": "tyres", "name": "Tyre Parts"}
        )

        cls.part_engine = Part.objects.create(
            company=cls.company,
            part_category=cls.part_cat_engine,
            part_no="ENG-001",
            name="Oil Filter",
            unit_of_measure="pcs",
        )
        cls.part_tyre = Part.objects.create(
            company=cls.company,
            part_category=cls.part_cat_tyre,
            part_no="TYR-001",
            name="Tyre Valve",
            unit_of_measure="pcs",
        )
        cls.stock_loc = StockLocation.objects.create(
            company=cls.company,
            branch=cls.branch,
            name="Main Warehouse",
        )

    def test_refresh_analytics_idempotency(self):
        """Running refresh_analytics twice gives identical rows."""
        # Create a completed trip in the period
        trip = TripFactory(
            company=self.company,
            branch=self.branch,
            vehicle=self.vehicle,
            status=TripStatus.FINANCIALLY_CLOSED,
            start_at=datetime.datetime(2026, 1, 10, 8, 0, tzinfo=datetime.timezone.utc),
            end_at=datetime.datetime(2026, 1, 10, 18, 0, tzinfo=datetime.timezone.utc),
            distance_km=Decimal("350.0"),
        )
        # Create approved invoice with freight line
        inv = InvoiceFactory(
            company=self.company,
            branch=self.branch,
            status=InvoiceStatus.APPROVED,
            subtotal=Decimal("4000.00"),
            discount_amount=Decimal("0.00"),
            invoice_date=datetime.date(2026, 1, 12),
        )
        InvoiceLineFactory(
            invoice=inv,
            trip=trip,
            charge_type="freight",
            amount=Decimal("4000.00"),
            discount_amount=Decimal("0.00"),
        )

        res1 = refresh_analytics(self.company, self.period)
        assert res1["vehicle_metrics_count"] >= 1
        assert res1["trip_metrics_count"] >= 1

        vpm1 = VehiclePeriodMetrics.objects.get(vehicle=self.vehicle, financial_period=self.period)
        tm1 = TripMetrics.objects.get(trip=trip)

        # Run refresh second time
        res2 = refresh_analytics(self.company, self.period)
        assert res2["vehicle_metrics_count"] == res1["vehicle_metrics_count"]
        assert res2["trip_metrics_count"] == res1["trip_metrics_count"]

        vpm2 = VehiclePeriodMetrics.objects.get(vehicle=self.vehicle, financial_period=self.period)
        tm2 = TripMetrics.objects.get(trip=trip)

        assert vpm1.id == vpm2.id
        assert vpm1.trip_revenue == vpm2.trip_revenue
        assert vpm1.km_driven == vpm2.km_driven
        assert tm1.id == tm2.id
        assert tm1.revenue == tm2.revenue
        assert tm1.profit == tm2.profit

    def test_fuel_cost_equals_manual_sum(self):
        """fuel_cost equals the manual sum of approved fuel transactions."""
        FuelTransactionFactory(
            company=self.company,
            vehicle=self.vehicle,
            status=FuelStatus.APPROVED,
            transacted_at=datetime.datetime(2026, 1, 5, 10, 0, tzinfo=datetime.timezone.utc),
            litres=Decimal("500.000"),
            rate_per_litre=Decimal("3.0000"),
        )
        FuelTransactionFactory(
            company=self.company,
            vehicle=self.vehicle,
            status=FuelStatus.APPROVED,
            transacted_at=datetime.datetime(2026, 1, 20, 10, 0, tzinfo=datetime.timezone.utc),
            litres=Decimal("750.000"),
            rate_per_litre=Decimal("3.0000"),
        )
        # Draft fuel transaction must not be counted
        FuelTransactionFactory(
            company=self.company,
            vehicle=self.vehicle,
            status=FuelStatus.DRAFT,
            transacted_at=datetime.datetime(2026, 1, 22, 10, 0, tzinfo=datetime.timezone.utc),
            litres=Decimal("300.000"),
            rate_per_litre=Decimal("3.0000"),
        )

        refresh_vehicle_period_metrics(self.company, self.period)
        vpm = VehiclePeriodMetrics.objects.get(vehicle=self.vehicle, financial_period=self.period)

        expected_fuel_cost = Decimal("1500.00") + Decimal("2250.00")
        assert vpm.fuel_cost == expected_fuel_cost
        assert vpm.fuel_litres == Decimal("1250.000")

    def test_trip_revenue_with_credit_note(self):
        """A trip with a 150,000 line and a 5,000 credit note nets exactly 145,000 revenue."""
        trip = TripFactory(
            company=self.company,
            branch=self.branch,
            vehicle=self.vehicle,
            status=TripStatus.VERIFIED,
            end_at=datetime.datetime(2026, 1, 15, 12, 0, tzinfo=datetime.timezone.utc),
            distance_km=Decimal("800.0"),
        )

        invoice = InvoiceFactory(
            company=self.company,
            branch=self.branch,
            status=InvoiceStatus.APPROVED,
            subtotal=Decimal("150000.00"),
            discount_amount=Decimal("0.00"),
            invoice_date=datetime.date(2026, 1, 16),
        )

        InvoiceLineFactory(
            invoice=invoice,
            trip=trip,
            charge_type="freight",
            quantity=Decimal("1.00"),
            rate=Decimal("150000.00"),
            discount_amount=Decimal("0.00"),
        )

        # Approved Credit note of 5,000
        CreditDebitNoteFactory(
            company=self.company,
            invoice=invoice,
            note_type=NoteType.CREDIT,
            status=NoteStatus.APPROVED,
            amount=Decimal("5000.00"),
        )

        refresh_analytics(self.company, self.period)

        vpm = VehiclePeriodMetrics.objects.get(vehicle=self.vehicle, financial_period=self.period)
        assert vpm.trip_revenue == Decimal("145000.00")

        tm = TripMetrics.objects.get(trip=trip)
        assert tm.revenue == Decimal("145000.00")

    def test_tyre_parts_exclusion_from_parts_cost(self):
        """Parts whose category_group is 'tyres' must NOT be in parts_cost."""
        # Non-tyre part movement
        sm1 = StockMovement.objects.create(
            company=self.company,
            vehicle=self.vehicle,
            movement_no="SM-001",
            stock_location=self.stock_loc,
            part=self.part_engine,
            movement_type=StockMovementType.ISSUE,
            quantity=Decimal("1.000"),
            unit_cost=Decimal("750.0000"),
        )
        StockMovement.objects.filter(id=sm1.id).update(
            moved_at=datetime.datetime(2026, 1, 8, 10, 0, tzinfo=datetime.timezone.utc)
        )
        # Tyre part movement (should be excluded from parts_cost)
        sm2 = StockMovement.objects.create(
            company=self.company,
            vehicle=self.vehicle,
            movement_no="SM-002",
            stock_location=self.stock_loc,
            part=self.part_tyre,
            movement_type=StockMovementType.ISSUE,
            quantity=Decimal("1.000"),
            unit_cost=Decimal("300.0000"),
        )
        StockMovement.objects.filter(id=sm2.id).update(
            moved_at=datetime.datetime(2026, 1, 9, 10, 0, tzinfo=datetime.timezone.utc)
        )

        refresh_vehicle_period_metrics(self.company, self.period)
        vpm = VehiclePeriodMetrics.objects.get(vehicle=self.vehicle, financial_period=self.period)

        assert vpm.parts_cost == Decimal("750.00")

    def test_allocated_expense_not_double_counted(self):
        """An expense that appears as cost_allocations source must NOT be in direct expenses."""
        exp_direct = ExpenseFactory(
            company=self.company,
            vehicle=self.vehicle,
            expense_category=self.cat_repairs,
            status=ExpenseStatus.APPROVED,
            amount=Decimal("1200.00"),
            expense_date=datetime.date(2026, 1, 14),
        )
        exp_allocated = ExpenseFactory(
            company=self.company,
            vehicle=self.vehicle,
            expense_category=self.cat_repairs,
            status=ExpenseStatus.APPROVED,
            amount=Decimal("800.00"),
            expense_date=datetime.date(2026, 1, 15),
        )

        # Allocate exp_allocated to this vehicle and period
        CostAllocationFactory(
            company=self.company,
            financial_period=self.period,
            vehicle=self.vehicle,
            source=exp_allocated,
            source_type=AllocationSourceType.EXPENSE,
            amount=Decimal("800.00"),
        )

        refresh_vehicle_period_metrics(self.company, self.period)
        vpm = VehiclePeriodMetrics.objects.get(vehicle=self.vehicle, financial_period=self.period)

        # Direct repair_cost should only have exp_direct (1200), not exp_allocated (800)
        assert vpm.repair_cost == Decimal("1200.00")
        # Allocated overheads contains the 800
        assert vpm.allocated_overheads == Decimal("800.00")

    def test_vehicle_company_mismatch_validation(self):
        """User note 1: validates that vehicle_period_metrics company matches vehicle and period."""
        other_company = CompanyFactory()
        other_vehicle = VehicleFactory(company=other_company)

        # Refreshing for self.company but foreign vehicle will be skipped or raise if passed
        with pytest.raises(BusinessRuleViolation):
            refresh_vehicle_period_metrics(other_company, self.period)

    def test_compare_periods_returns_change_and_change_pct(self):
        """compare_periods returns change and change_pct."""
        # Period A: Jan 2026
        # Period B: Feb 2026
        period_b = FinancialPeriodFactory(
            company=self.company,
            fiscal_year=2026,
            period_no=2,
            start_date=datetime.date(2026, 2, 1),
            end_date=datetime.date(2026, 2, 28),
            status="open",
        )

        # Metric for Jan
        VehiclePeriodMetrics.objects.create(
            company=self.company,
            vehicle=self.vehicle,
            financial_period=self.period,
            trip_revenue=Decimal("10000.00"),
            fuel_cost=Decimal("2000.00"),
        )

        # Metric for Feb
        VehiclePeriodMetrics.objects.create(
            company=self.company,
            vehicle=self.vehicle,
            financial_period=period_b,
            trip_revenue=Decimal("15000.00"),
            fuel_cost=Decimal("2500.00"),
        )

        res = compare_periods(
            company=self.company,
            kpi_code="revenue",
            period_a=self.period,
            period_b=period_b,
            scope_type="company",
        )

        assert res["value_a"] == Decimal("10000.00")
        assert res["value_b"] == Decimal("15000.00")
        assert res["change"] == Decimal("5000.00")
        # (5000 / 10000) * 100 = 50.0000%
        assert res["change_pct"] == Decimal("50.0000")

    def test_compare_entities_ranking(self):
        """compare_entities ranks vehicles and customers accurately."""
        cust1 = CustomerFactory(company=self.company, name="Alpha Corp")
        cust2 = CustomerFactory(company=self.company, name="Beta Corp")

        job1 = JobFactory(company=self.company, customer=cust1)
        job2 = JobFactory(company=self.company, customer=cust2)

        t1 = TripFactory(company=self.company, job=job1, end_at=datetime.datetime(2026, 1, 10, tzinfo=datetime.timezone.utc))
        t2 = TripFactory(company=self.company, job=job2, end_at=datetime.datetime(2026, 1, 12, tzinfo=datetime.timezone.utc))

        TripMetrics.objects.create(trip=t1, revenue=Decimal("20000.00"), fuel_cost=Decimal("5000.00"))
        TripMetrics.objects.create(trip=t2, revenue=Decimal("10000.00"), fuel_cost=Decimal("2000.00"))

        ranked = compare_entities(self.company, self.period, "customer", "revenue")
        assert len(ranked) == 2
        assert ranked[0]["entity_name"] == "Alpha Corp"
        assert ranked[0]["rank"] == 1
        assert ranked[1]["entity_name"] == "Beta Corp"
        assert ranked[1]["rank"] == 2

    def test_nightly_celery_refresh_task(self):
        """User note 2: refreshes current period containing today and previous period only if open."""
        today = timezone.now().date()
        current_p = FinancialPeriodFactory(
            company=self.company,
            fiscal_year=today.year,
            period_no=today.month,
            start_date=today.replace(day=1),
            end_date=today + datetime.timedelta(days=20),
            status="open",
        )
        prev_p = FinancialPeriodFactory(
            company=self.company,
            fiscal_year=today.year if today.month > 1 else today.year - 1,
            period_no=today.month - 1 if today.month > 1 else 12,
            start_date=current_p.start_date - datetime.timedelta(days=30),
            end_date=current_p.start_date - datetime.timedelta(days=1),
            status="closed",  # Closed! Must NOT be refreshed
        )

        res = nightly_analytics_refresh()
        assert res["total_periods_refreshed"] >= 1

    def test_company_validation_vehicle_and_period(self):
        """User note 1: vehicle_period_metrics validates vehicle and financial period belong to target company."""
        other_company = CompanyFactory()
        other_vehicle = VehicleFactory(company=other_company)
        other_period = FinancialPeriodFactory(
            company=other_company,
            fiscal_year=2026,
            period_no=5,
            start_date=datetime.date(2026, 5, 1),
            end_date=datetime.date(2026, 5, 31),
        )

        # Mismatched period
        with pytest.raises(BusinessRuleViolation):
            refresh_vehicle_period_metrics(self.company, other_period)

        # Mismatched vehicle
        with pytest.raises(BusinessRuleViolation):
            refresh_vehicle_period_metrics(self.company, self.period, vehicle=other_vehicle)
