from decimal import Decimal
import factory
from django.utils import timezone
from apps.platform.tests.factories import BranchFactory, CompanyFactory, UserFactory
from apps.masterdata.tests.factories import DriverFactory, LocationFactory, VehicleFactory, VendorFactory
from apps.operations.tests.factories import TripFactory
from apps.costs.models import (
    AdvanceStatus,
    AllocationBasis,
    AllocationSourceType,
    CategoryStatus,
    CostAllocation,
    DriverAdvance,
    Expense,
    ExpenseCategory,
    ExpensePolicy,
    ExpenseStatus,
    FuelSensorReading,
    FuelSensorReadingType,
    FuelSource,
    FuelStatus,
    FuelTransaction,
    FuelType,
    Incentive,
    IncentiveStatus,
    PolicyAppliesTo,
    PolicyLimitBasis,
)


class ExpenseCategoryFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = ExpenseCategory

    company = factory.SubFactory(CompanyFactory)
    code = factory.Sequence(lambda n: f"CAT_{n}")
    name = factory.Sequence(lambda n: f"Category {n}")
    requires_receipt = True
    is_approved_category = True
    status = CategoryStatus.ACTIVE


class ExpensePolicyFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = ExpensePolicy

    company = factory.LazyAttribute(lambda o: o.expense_category.company)
    expense_category = factory.SubFactory(ExpenseCategoryFactory)
    applies_to = PolicyAppliesTo.TRIP
    limit_amount = Decimal("500.00")
    limit_basis = PolicyLimitBasis.PER_TRANSACTION
    unusual_amount_threshold = Decimal("1000.00")
    status = CategoryStatus.ACTIVE


class DriverAdvanceFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = DriverAdvance

    company = factory.SubFactory(CompanyFactory)
    advance_no = factory.Sequence(lambda n: f"DXB-ADV-{n:04d}")
    driver = factory.LazyAttribute(lambda o: DriverFactory(company=o.company))
    amount = Decimal("1000.00")
    issued_at = factory.LazyFunction(timezone.now)
    settled_amount = Decimal("0.00")
    status = AdvanceStatus.OPEN


class FuelTransactionFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = FuelTransaction

    company = factory.SubFactory(CompanyFactory)
    branch = factory.LazyAttribute(lambda o: BranchFactory(company=o.company))
    fuel_no = factory.Sequence(lambda n: f"DXB-FUEL-{n:04d}")
    transacted_at = factory.LazyFunction(timezone.now)
    vehicle = factory.LazyAttribute(lambda o: VehicleFactory(company=o.company))
    fuel_type = FuelType.DIESEL
    litres = Decimal("100.000")
    rate_per_litre = Decimal("3.5000")
    source = FuelSource.MANUAL
    status = FuelStatus.DRAFT


class FuelSensorReadingFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = FuelSensorReading

    vehicle = factory.SubFactory(VehicleFactory)
    recorded_at = factory.LazyFunction(timezone.now)
    reading_type = FuelSensorReadingType.LEVEL
    fuel_level_litres = Decimal("200.000")


class ExpenseFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = Expense

    company = factory.SubFactory(CompanyFactory)
    branch = factory.LazyAttribute(lambda o: BranchFactory(company=o.company))
    expense_no = factory.Sequence(lambda n: f"DXB-EXP-{n:04d}")
    expense_date = factory.LazyFunction(lambda: timezone.now().date())
    expense_category = factory.LazyAttribute(lambda o: ExpenseCategoryFactory(company=o.company))
    amount = Decimal("250.00")
    status = ExpenseStatus.DRAFT


class IncentiveFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = Incentive

    company = factory.SubFactory(CompanyFactory)
    driver = factory.LazyAttribute(lambda o: DriverFactory(company=o.company))
    incentive_date = factory.LazyFunction(lambda: timezone.now().date())
    incentive_type = "safety_bonus"
    amount = Decimal("500.00")
    status = IncentiveStatus.DRAFT


class CostAllocationFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = CostAllocation

    company = factory.SubFactory(CompanyFactory)
    source_type = AllocationSourceType.OVERHEAD
    vehicle = factory.LazyAttribute(lambda o: VehicleFactory(company=o.company))
    amount = Decimal("100.00")
    basis = AllocationBasis.FIXED
