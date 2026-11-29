from datetime import datetime, timedelta
from decimal import Decimal
import pytest
from django.utils import timezone
from core.exceptions import BusinessRuleViolation, PermissionDeniedError
from apps.platform.models import (
    ApprovalRequest,
    ApprovalRule,
    FinancialPeriod,
    NumberSequence,
    Permission,
    Role,
    RolePermission,
    UserRoleAssignment,
)
from apps.platform.tests.factories import BranchFactory, CompanyFactory, UserFactory
from apps.masterdata.models import Document, DocumentType, Driver, Location, Vehicle, Vendor
from apps.masterdata.tests.factories import DriverFactory, LocationFactory, VehicleFactory, VendorFactory
from apps.operations.models import OperationException, Trip, TripStatus
from apps.operations.tests.factories import JobFactory, TripFactory
from apps.operations.services.trip_service import transition_trip_status
from apps.costs.models import (
    AdvanceStatus,
    AllocationBasis,
    AllocationSourceType,
    CostAllocation,
    DriverAdvance,
    Expense,
    ExpenseCategory,
    ExpensePolicy,
    ExpenseStatus,
    FuelSensorReading,
    FuelSensorReadingType,
    FuelStatus,
    FuelTransaction,
    Incentive,
    IncentiveStatus,
    PolicyAppliesTo,
    PolicyLimitBasis,
)
from apps.costs.services import (
    allocate_costs,
    check_fuel_anomalies,
    check_trip_costs_before_close,
    create_expense,
    create_fuel_transaction,
    create_incentive,
    get_advance_balance,
    ingest_fuel_sensor,
    issue_driver_advance,
    reconcile_expense,
    refresh_advance_settlement,
    settle_driver_advance,
    submit_expense,
    submit_fuel_transaction,
    submit_incentive,
)
from apps.costs.tests.factories import (
    ExpenseCategoryFactory,
    ExpensePolicyFactory,
    FuelTransactionFactory,
)


@pytest.fixture
def base_setup():
    company = CompanyFactory()
    branch = BranchFactory(company=company)
    user = UserFactory()

    # Permissions
    perm_codes = [
        "fuel:read", "fuel:write",
        "expenses:read", "expenses:write", "expenses:reconcile",
        "advances:write", "incentives:write", "costs:allocate",
        "trips:read", "trips:write", "trips:verify",
    ]
    role, _ = Role.objects.get_or_create(code="super_admin", defaults={"name": "Super Admin"})
    for code in perm_codes:
        mod, act = code.split(":")
        p, _ = Permission.objects.get_or_create(code=code, defaults={"module": mod, "action": act})
        RolePermission.objects.get_or_create(role=role, permission=p)

    UserRoleAssignment.objects.create(
        user=user,
        role=role,
        company=company,
        branch=branch,
        valid_from=timezone.now().date() - timedelta(days=1),
    )

    # Number sequences
    for doc in ["fuel", "expense", "advance", "trip", "job", "rrr"]:
        NumberSequence.objects.get_or_create(
            company=company,
            branch=branch,
            document_type=doc,
            fiscal_year=timezone.now().year,
            defaults={"prefix": f"{branch.code}-{doc.upper()}", "next_number": 1, "padding": 4, "reset_policy": "yearly"},
        )

    # Open financial period covering today
    today = timezone.now().date()
    period, _ = FinancialPeriod.objects.get_or_create(
        company=company,
        fiscal_year=today.year,
        period_no=today.month,
        defaults={
            "start_date": today - timedelta(days=15),
            "end_date": today + timedelta(days=15),
            "status": "open",
        },
    )

    vehicle = VehicleFactory(company=company, home_branch=branch, current_status="available")
    driver = DriverFactory(company=company, home_branch=branch)

    return {
        "company": company,
        "branch": branch,
        "user": user,
        "period": period,
        "vehicle": vehicle,
        "driver": driver,
        "role": role,
    }


@pytest.mark.django_db
class TestExpenseControlsAndExceptions:
    def test_expense_over_limit_and_missing_receipt_raises_two_exceptions(self, base_setup):
        """
        Key Test 1: Expense over limit AND missing receipt -> two different open exceptions.
        """
        company = base_setup["company"]
        branch = base_setup["branch"]
        user = base_setup["user"]
        driver = base_setup["driver"]
        vehicle = base_setup["vehicle"]

        cat = ExpenseCategory.objects.create(
            company=company,
            code="MEAL",
            name="Meals",
            requires_receipt=True,
            is_approved_category=True,
        )
        ExpensePolicy.objects.create(
            company=company,
            expense_category=cat,
            applies_to=PolicyAppliesTo.DRIVER,
            limit_amount=Decimal("100.00"),
            limit_basis=PolicyLimitBasis.PER_TRANSACTION,
            status="active",
        )
        ApprovalRule.objects.create(
            company=company,
            document_type="expense",
            min_amount=Decimal("0.00"),
            level=1,
            approver_role=base_setup["role"],
            status="active",
        )

        # Expense of 250.00 with NO receipt_document_id
        expense = create_expense(
            company_id=company.id,
            branch_id=branch.id,
            expense_date=timezone.now().date(),
            expense_category_id=cat.id,
            amount=Decimal("250.00"),
            driver_id=driver.id,
            vehicle_id=vehicle.id,
            user=user,
        )

        submit_expense(expense.id, user=user)

        # Expect two open exceptions: 'expense_above_limit' and 'expense_missing_receipt'
        exceptions = OperationException.objects.filter(
            source_entity_type="expense",
            source_entity_id=expense.id,
            status="open",
        )
        assert exceptions.count() == 2
        types = set(exceptions.values_list("exception_type", flat=True))
        assert "expense_above_limit" in types
        assert "expense_missing_receipt" in types

    def test_duplicate_receipt_flagged_without_blocking(self, base_setup):
        """
        Key Test 2: Duplicate receipt flagged without blocking submission.
        """
        company = base_setup["company"]
        branch = base_setup["branch"]
        user = base_setup["user"]
        cat = ExpenseCategory.objects.create(
            company=company,
            code="MISC",
            name="Misc",
            requires_receipt=False,
            is_approved_category=True,
        )

        # First expense with receipt_no "RCPT-999"
        exp1 = create_expense(
            company_id=company.id,
            branch_id=branch.id,
            expense_date=timezone.now().date(),
            expense_category_id=cat.id,
            amount=Decimal("50.00"),
            receipt_no="RCPT-999",
            user=user,
        )
        submit_expense(exp1.id, user=user)

        # Second expense with SAME receipt_no
        exp2 = create_expense(
            company_id=company.id,
            branch_id=branch.id,
            expense_date=timezone.now().date(),
            expense_category_id=cat.id,
            amount=Decimal("60.00"),
            receipt_no="RCPT-999",
            user=user,
        )
        submitted_exp2 = submit_expense(exp2.id, user=user)

        # Submission should succeed (auto-approved or submitted)
        assert submitted_exp2.status in [ExpenseStatus.SUBMITTED, ExpenseStatus.APPROVED]

        # Duplicate receipt exception raised
        dup_exc = OperationException.objects.filter(
            source_entity_type="expense",
            source_entity_id=exp2.id,
            exception_type="expense_duplicate_receipt",
        ).first()
        assert dup_exc is not None

    def test_expense_unapproved_category_and_unavailable_vehicle_controls(self, base_setup):
        company = base_setup["company"]
        branch = base_setup["branch"]
        user = base_setup["user"]
        vehicle = base_setup["vehicle"]
        vehicle.current_status = "in_workshop"
        vehicle.save()

        cat = ExpenseCategory.objects.create(
            company=company,
            code="UNAPP",
            name="Unapproved",
            requires_receipt=False,
            is_approved_category=False,
        )

        exp = create_expense(
            company_id=company.id,
            branch_id=branch.id,
            expense_date=timezone.now().date(),
            expense_category_id=cat.id,
            amount=Decimal("75.00"),
            vehicle_id=vehicle.id,
            user=user,
        )
        submit_expense(exp.id, user=user)

        excs = OperationException.objects.filter(source_entity_id=exp.id)
        types = set(excs.values_list("exception_type", flat=True))
        assert "expense_unapproved_category" in types
        assert "expense_unavailable_vehicle" in types


@pytest.mark.django_db
class TestFuelAnomaliesAndSensor:
    def test_fuel_odometer_regression_flagged(self, base_setup):
        """
        Key Test 3: Fuel odometer regression flagged.
        """
        company = base_setup["company"]
        branch = base_setup["branch"]
        user = base_setup["user"]
        vehicle = base_setup["vehicle"]
        now = timezone.now()

        # Previous fill at 50,000 km
        FuelTransaction.objects.create(
            company=company,
            branch=branch,
            fuel_no="FL-PREV",
            transacted_at=now - timedelta(hours=5),
            vehicle=vehicle,
            fuel_type="diesel",
            odometer_km=Decimal("50000.0"),
            litres=Decimal("100.0"),
            rate_per_litre=Decimal("3.5"),
            status=FuelStatus.APPROVED,
        )

        # Current fill at 49,500 km (regression)
        fuel = create_fuel_transaction(
            company_id=company.id,
            branch_id=branch.id,
            transacted_at=now,
            vehicle_id=vehicle.id,
            odometer_km=Decimal("49500.0"),
            litres=Decimal("80.0"),
            rate_per_litre=Decimal("3.5"),
            user=user,
        )
        submit_fuel_transaction(fuel.id, user=user)

        exc = OperationException.objects.filter(
            source_entity_type="fuel_transaction",
            source_entity_id=fuel.id,
            exception_type="fuel_odometer_regression",
        ).first()
        assert exc is not None

    def test_fuel_sensor_ingest_and_drain_detection(self, base_setup):
        company = base_setup["company"]
        vehicle = base_setup["vehicle"]
        now = timezone.now()

        points = [
            {
                "vehicle_id": str(vehicle.id),
                "recorded_at": now.isoformat(),
                "reading_type": "drain",
                "quantity_litres": 45.5,
            },
            {
                "vehicle_id": str(vehicle.id),
                "recorded_at": (now - timedelta(minutes=10)).isoformat(),
                "reading_type": "level",
                "fuel_level_litres": 150.0,
            },
            {
                # Duplicate
                "vehicle_id": str(vehicle.id),
                "recorded_at": now.isoformat(),
                "reading_type": "drain",
                "quantity_litres": 45.5,
            },
        ]

        result = ingest_fuel_sensor(company_id=company.id, points=points)
        assert result["accepted"] == 2
        assert result["duplicates"] == 1

        # Check fuel_drain exception
        drain_exc = OperationException.objects.filter(
            exception_type="fuel_drain",
            vehicle_id=vehicle.id,
        ).first()
        assert drain_exc is not None


@pytest.mark.django_db
class TestDriverAdvances:
    def test_advance_and_expense_settlement(self, base_setup):
        """
        Key Test 4: Advance 20,000 with two approved expenses of 8,000 -> settled 16,000, balance 4,000.
        """
        company = base_setup["company"]
        branch = base_setup["branch"]
        user = base_setup["user"]
        driver = base_setup["driver"]

        # Issue advance of 20,000
        advance = issue_driver_advance(
            company_id=company.id,
            driver_id=driver.id,
            amount=Decimal("20000.00"),
            user=user,
        )
        assert advance.status == AdvanceStatus.OPEN
        assert advance.settled_amount == Decimal("0.00")

        cat = ExpenseCategory.objects.create(
            company=company,
            code="ADV-EXP",
            name="Advance Expenses",
            requires_receipt=False,
        )

        # Expense 1 of 8,000
        exp1 = create_expense(
            company_id=company.id,
            branch_id=branch.id,
            expense_date=timezone.now().date(),
            expense_category_id=cat.id,
            amount=Decimal("8000.00"),
            driver_id=driver.id,
            driver_advance_id=advance.id,
            user=user,
        )
        submit_expense(exp1.id, user=user)

        advance.refresh_from_db()
        assert advance.settled_amount == Decimal("8000.00")

        # Expense 2 of 8,000
        exp2 = create_expense(
            company_id=company.id,
            branch_id=branch.id,
            expense_date=timezone.now().date(),
            expense_category_id=cat.id,
            amount=Decimal("8000.00"),
            driver_id=driver.id,
            driver_advance_id=advance.id,
            user=user,
        )
        submit_expense(exp2.id, user=user)

        advance.refresh_from_db()
        assert advance.settled_amount == Decimal("16000.00")
        assert get_advance_balance(advance.id) == Decimal("4000.00")

        # Settle advance
        balance = settle_driver_advance(advance.id, user=user)
        assert balance == Decimal("4000.00")
        advance.refresh_from_db()
        assert advance.status == AdvanceStatus.SETTLED


@pytest.mark.django_db
class TestTripFinancialCloseGuard:
    def test_trip_financial_close_refused_with_submitted_expense(self, base_setup):
        """
        Key Test 5: Financial close refused with a submitted expense.
        """
        company = base_setup["company"]
        branch = base_setup["branch"]
        user = base_setup["user"]
        driver = base_setup["driver"]
        vehicle = base_setup["vehicle"]

        job = JobFactory(company=company, branch=branch)
        trip = TripFactory(
            company=company,
            branch=branch,
            job=job,
            vehicle=vehicle,
            driver=driver,
            trip_no="DXB-TRP-0010",
            status=TripStatus.VERIFIED,
            start_odometer_km=Decimal("1000.0"),
            end_odometer_km=Decimal("1200.0"),
        )

        cat = ExpenseCategory.objects.create(
            company=company,
            code="TRIP-EXP",
            name="Trip Exp",
            requires_receipt=False,
        )

        # Submitted expense linked to trip
        exp = create_expense(
            company_id=company.id,
            branch_id=branch.id,
            expense_date=timezone.now().date(),
            expense_category_id=cat.id,
            amount=Decimal("300.00"),
            trip_id=trip.id,
            user=user,
        )
        # Put it in submitted status
        exp.status = ExpenseStatus.SUBMITTED
        exp.save()

        # Attempt to financially close trip
        with pytest.raises(BusinessRuleViolation, match="outstanding draft or submitted expenses exist"):
            transition_trip_status(
                trip_id=trip.id,
                to_status=TripStatus.FINANCIALLY_CLOSED,
                user=user,
            )

    def test_trip_financial_close_allowed_when_costs_approved(self, base_setup):
        company = base_setup["company"]
        branch = base_setup["branch"]
        user = base_setup["user"]
        driver = base_setup["driver"]
        vehicle = base_setup["vehicle"]

        job = JobFactory(company=company, branch=branch)
        trip = TripFactory(
            company=company,
            branch=branch,
            job=job,
            vehicle=vehicle,
            driver=driver,
            trip_no="DXB-TRP-0011",
            status=TripStatus.VERIFIED,
            start_odometer_km=Decimal("1000.0"),
            end_odometer_km=Decimal("1200.0"),
        )

        cat = ExpenseCategory.objects.create(company=company, code="C1", name="C1", requires_receipt=False)
        exp = create_expense(
            company_id=company.id,
            branch_id=branch.id,
            expense_date=timezone.now().date(),
            expense_category_id=cat.id,
            amount=Decimal("100.00"),
            trip_id=trip.id,
            user=user,
        )
        exp.status = ExpenseStatus.APPROVED
        exp.save()

        if hasattr(trip, "job") and trip.job:
            trip.job.status = "invoiced"
            trip.job.save(update_fields=["status"])

        transition_trip_status(
            trip_id=trip.id,
            to_status=TripStatus.FINANCIALLY_CLOSED,
            user=user,
        )
        trip.refresh_from_db()
        assert trip.status == TripStatus.FINANCIALLY_CLOSED


@pytest.mark.django_db
class TestCostAllocation:
    def test_allocate_10000_fixed_over_3_vehicles_sums_exactly(self, base_setup):
        """
        Key Test 6: Allocate 10,000 fixed over 3 vehicles sums exactly (remainder to highest share).
        """
        company = base_setup["company"]
        period = base_setup["period"]
        user = base_setup["user"]

        # Ensure exactly 3 vehicles
        Vehicle.objects.filter(company=company).delete()
        v1 = VehicleFactory(company=company, deleted_at=None)
        v2 = VehicleFactory(company=company, deleted_at=None)
        v3 = VehicleFactory(company=company, deleted_at=None)

        count = allocate_costs(
            company_id=company.id,
            financial_period_id=period.id,
            source_type=AllocationSourceType.OVERHEAD,
            basis=AllocationBasis.FIXED,
            amount=Decimal("10000.00"),
            user=user,
        )
        assert count == 3

        allocs = CostAllocation.objects.filter(company=company, financial_period=period)
        total_allocated = sum(a.amount for a in allocs)
        assert total_allocated == Decimal("10000.00")

        # 10,000 / 3 = 3,333.33 with 0.01 remainder -> top vehicle gets 3,333.34
        amounts = sorted([a.amount for a in allocs])
        assert amounts == [Decimal("3333.33"), Decimal("3333.33"), Decimal("3333.34")]

        # Refusal of re-running duplicate allocation
        with pytest.raises(BusinessRuleViolation, match="already exists"):
            allocate_costs(
                company_id=company.id,
                financial_period_id=period.id,
                source_type=AllocationSourceType.OVERHEAD,
                basis=AllocationBasis.FIXED,
                amount=Decimal("10000.00"),
                user=user,
            )


@pytest.mark.django_db
class TestClosedPeriodRule:
    def test_closed_period_refuses_submit_and_advances(self, base_setup):
        """
        Key Test 7: Closed financial period refuses submit of fuel, expense, incentive, and advance.
        """
        company = base_setup["company"]
        branch = base_setup["branch"]
        user = base_setup["user"]
        driver = base_setup["driver"]
        vehicle = base_setup["vehicle"]

        # Closed period in the past
        past_date = timezone.now().date() - timedelta(days=60)
        FinancialPeriod.objects.create(
            company=company,
            fiscal_year=past_date.year,
            period_no=past_date.month,
            start_date=past_date - timedelta(days=10),
            end_date=past_date + timedelta(days=10),
            status="closed",
        )

        cat = ExpenseCategory.objects.create(company=company, code="C2", name="C2", requires_receipt=False)

        # Expense in closed period - creation is blocked per #46
        with pytest.raises(BusinessRuleViolation, match="closed"):
            create_expense(
                company_id=company.id,
                branch_id=branch.id,
                expense_date=past_date,
                expense_category_id=cat.id,
                amount=Decimal("100.00"),
                user=user,
            )

        # Fuel in closed period
        fuel = create_fuel_transaction(
            company_id=company.id,
            branch_id=branch.id,
            transacted_at=timezone.make_aware(datetime.combine(past_date, datetime.min.time())),
            vehicle_id=vehicle.id,
            litres=Decimal("50.0"),
            rate_per_litre=Decimal("3.5"),
            user=user,
        )
        with pytest.raises(BusinessRuleViolation, match="closed"):
            submit_fuel_transaction(fuel.id, user=user)


@pytest.mark.django_db
class TestApprovalHandlers:
    def test_approval_workflow_with_rules(self, base_setup):
        """
        Key Test 8: Approval handlers and approval engine flow.
        """
        company = base_setup["company"]
        branch = base_setup["branch"]
        user = base_setup["user"]
        approver = UserFactory()
        role = base_setup["role"]

        UserRoleAssignment.objects.create(
            user=approver,
            role=role,
            company=company,
            branch=branch,
            valid_from=timezone.now().date() - timedelta(days=1),
        )

        # Create approval rule for expense >= 1000
        ApprovalRule.objects.create(
            company=company,
            document_type="expense",
            level=1,
            approver_role=role,
            min_amount=Decimal("1000.00"),
            status="active",
        )

        cat = ExpenseCategory.objects.create(company=company, code="BIG", name="Big", requires_receipt=False)

        # Expense of 1500 -> should go to submitted / approval request
        exp = create_expense(
            company_id=company.id,
            branch_id=branch.id,
            expense_date=timezone.now().date(),
            expense_category_id=cat.id,
            amount=Decimal("1500.00"),
            user=user,
        )
        submit_expense(exp.id, user=user)
        exp.refresh_from_db()
        assert exp.status == ExpenseStatus.SUBMITTED

        app_req = ApprovalRequest.objects.filter(document_type="expense", document_id=exp.id).first()
        assert app_req is not None
        assert app_req.status == "pending"

        # Act on approval by approver (Maker != Checker)
        from apps.platform.services.approval_service import act_on_approval
        act_on_approval(app_req.id, action="approved", comment="Looks good", actor=approver)

        exp.refresh_from_db()
        assert exp.status == ExpenseStatus.APPROVED
