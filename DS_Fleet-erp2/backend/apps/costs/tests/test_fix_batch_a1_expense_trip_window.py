import datetime
from decimal import Decimal
import pytest
from django.utils import timezone
from apps.costs.models import Expense, ExpenseCategory
from apps.costs.services.expense_service import create_expense
from apps.operations.models import Dispatch, Trip, TripStatus
from apps.platform.models import Company
from apps.masterdata.tests.factories import DriverFactory, VehicleFactory
from apps.operations.tests.factories import JobFactory
from apps.platform.tests.factories import BranchFactory, CompanyFactory


@pytest.mark.django_db
def test_expense_date_outside_trip_window_planned_and_actual():
    company = Company.objects.filter(code="ML").first()
    if not company:
        company = CompanyFactory(code="ML", name="Momentum Logistics")
    branch = BranchFactory(company=company)
    vehicle = VehicleFactory(company=company, home_branch=branch)
    driver = DriverFactory(company=company, home_branch=branch)

    category, _ = ExpenseCategory.objects.get_or_create(
        company=company,
        code="TOLL_TEST",
        defaults={"name": "Toll Tax Test"},
    )

    # 1. Test case: Trip has NOT started -> uses planned departure/arrival
    # Planned window: 2026-11-10 to 2026-11-15
    job = JobFactory(company=company, branch=branch)
    dispatch = Dispatch.objects.create(
        job=job,
        vehicle=vehicle,
        driver=driver,
        planned_departure_at=timezone.make_aware(datetime.datetime(2026, 11, 10, 8, 0, 0)),
        eta_at=timezone.make_aware(datetime.datetime(2026, 11, 15, 18, 0, 0)),
    )
    trip_not_started = Trip.objects.create(
        company=company,
        branch=branch,
        trip_no="TRIP-PLAN-01",
        job=job,
        dispatch=dispatch,
        vehicle=vehicle,
        driver=driver,
        status=TripStatus.CREATED,
        start_at=None,
        end_at=None,
    )

    # Date before planned departure
    exp_early = Expense(
        company=company,
        branch=branch,
        expense_category=category,
        amount=Decimal("500.00"),
        expense_date=datetime.date(2026, 11, 8),
        trip=trip_not_started,
    )
    assert exp_early.is_date_outside_trip_window is True

    # Date after planned arrival
    exp_late = Expense(
        company=company,
        branch=branch,
        expense_category=category,
        amount=Decimal("500.00"),
        expense_date=datetime.date(2026, 11, 17),
        trip=trip_not_started,
    )
    assert exp_late.is_date_outside_trip_window is True

    # Date within planned window
    exp_inside = Expense(
        company=company,
        branch=branch,
        expense_category=category,
        amount=Decimal("500.00"),
        expense_date=datetime.date(2026, 11, 12),
        trip=trip_not_started,
    )
    assert exp_inside.is_date_outside_trip_window is False

    # 2. Test case: Trip HAS started -> uses actual start_at / end_at
    # Planned was 2026-11-10 to 2026-11-15, but actual started 2026-11-12 and delivered 2026-11-18
    vehicle2 = VehicleFactory(company=company, home_branch=branch)
    driver2 = DriverFactory(company=company, home_branch=branch)
    job2 = JobFactory(company=company, branch=branch)
    dispatch2 = Dispatch.objects.create(
        job=job2,
        vehicle=vehicle2,
        driver=driver2,
        planned_departure_at=timezone.make_aware(datetime.datetime(2026, 11, 10, 8, 0, 0)),
        eta_at=timezone.make_aware(datetime.datetime(2026, 11, 15, 18, 0, 0)),
    )
    trip_started = Trip.objects.create(
        company=company,
        branch=branch,
        trip_no="TRIP-ACTUAL-01",
        job=job2,
        dispatch=dispatch2,
        vehicle=vehicle2,
        driver=driver2,
        status=TripStatus.DELIVERED,
        start_at=timezone.make_aware(datetime.datetime(2026, 11, 12, 10, 0, 0)),
        delivered_at=timezone.make_aware(datetime.datetime(2026, 11, 18, 16, 0, 0)),
    )

    # Date 2026-11-11 is within planned window (10 to 15), BUT before actual start (12) -> must be flagged
    exp_before_actual = Expense(
        company=company,
        branch=branch,
        expense_category=category,
        amount=Decimal("500.00"),
        expense_date=datetime.date(2026, 11, 11),
        trip=trip_started,
    )
    assert exp_before_actual.is_date_outside_trip_window is True

    # Date 2026-11-16 is after planned delivery (15), BUT within actual window (12 to 18) -> must NOT be flagged
    exp_within_actual = Expense(
        company=company,
        branch=branch,
        expense_category=category,
        amount=Decimal("500.00"),
        expense_date=datetime.date(2026, 11, 16),
        trip=trip_started,
    )
    assert exp_within_actual.is_date_outside_trip_window is False

    # Date 2026-11-20 is after actual delivery (18) -> must be flagged
    exp_after_actual = Expense(
        company=company,
        branch=branch,
        expense_category=category,
        amount=Decimal("500.00"),
        expense_date=datetime.date(2026, 11, 20),
        trip=trip_started,
    )
    assert exp_after_actual.is_date_outside_trip_window is True

    from apps.platform.models import NumberSequence
    NumberSequence.objects.get_or_create(
        company=company,
        branch=branch,
        document_type="expense",
        defaults={"prefix": "EXP", "next_number": 1, "padding": 4, "reset_policy": "never"},
    )

    # 3. Saving is allowed even when warning is present (rule #46: warning only, save allowed)
    saved_exp = create_expense(
        company_id=company.id,
        branch_id=branch.id,
        expense_date=datetime.date(2026, 11, 20),
        expense_category_id=category.id,
        amount=Decimal("750.00"),
        trip_id=trip_started.id,
    )
    assert saved_exp.id is not None
    assert saved_exp.is_date_outside_trip_window is True
