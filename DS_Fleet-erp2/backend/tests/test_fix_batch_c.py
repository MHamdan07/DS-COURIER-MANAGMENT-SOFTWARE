import uuid
from decimal import Decimal
from datetime import date
import pytest
from django.utils import timezone
from rest_framework.exceptions import ValidationError
from rest_framework.test import APIRequestFactory, force_authenticate

from apps.platform.models import Company, Branch, User, Role, UserRoleAssignment, FinancialPeriod, Notification
from apps.platform.tests.factories import CompanyFactory, BranchFactory
from apps.platform.services.approval_service import (
    get_document_display_info,
    handle_missing_approval_rule,
)
from apps.masterdata.models import Vehicle, VehicleType, Driver, Vendor
from apps.masterdata.api.serializers import DriverSerializer
from apps.operations.models import OperationException, ExceptionType, ExceptionSourceModule
from apps.operations.api.views import OperationExceptionViewSet
from apps.costs.models import FuelTransaction, FuelStatus, Expense, ExpenseStatus
from apps.costs.services.fuel_service import submit_fuel_transaction
from apps.maintenance.models import Workshop, ServiceCategory, MaintenanceJob
from apps.maintenance.services.job_service import request_maintenance
from apps.maintenance.api.serializers import RequestMaintenanceSerializer, MaintenanceJobSerializer
from apps.analytics.models import VehiclePeriodMetrics
from core.exceptions import BusinessRuleViolation


@pytest.fixture
def c_setup(db):
    uid = uuid.uuid4().hex[:6]
    company = CompanyFactory(name=f"Batch C Co {uid}", code=f"C_{uid}")
    branch = BranchFactory(company=company)
    user = User.objects.create(
        full_name=f"Tester C {uid}",
        email=f"tester.c.{uid}@test.com",
        status="active",
    )
    role, _ = Role.objects.get_or_create(code="super_admin", defaults={"name": "Super Admin"})
    UserRoleAssignment.objects.create(user=user, role=role, company=company)

    vt = VehicleType.objects.create(code=f"VT_TRK_{uid}", name="Heavy Truck", category="truck_rigid")
    vehicle = Vehicle.objects.create(
        company=company,
        home_branch=branch,
        unit_no=f"TRK-{uid}",
        registration_no=f"REG-{uid}",
        vehicle_type=vt,
        current_status="available",
        current_odometer_km=Decimal("1000.0"),
    )

    driver = Driver.objects.create(
        company=company,
        home_branch=branch,
        employee_code=f"DRV-{uid}",
        full_name=f"Driver {uid}",
        status="active",
    )

    workshop = Workshop.objects.create(
        company=company,
        branch=branch,
        code=f"WS-{uid}",
        name=f"Workshop {uid}",
        workshop_type="in_house",
        status="active",
    )

    import calendar
    today = timezone.now().date()
    _, last_day = calendar.monthrange(today.year, today.month)
    period = FinancialPeriod.objects.create(
        company=company,
        period_no=today.month,
        fiscal_year=today.year,
        start_date=today.replace(day=1),
        end_date=today.replace(day=last_day),
        status="open",
    )

    return {
        "company": company,
        "branch": branch,
        "user": user,
        "vehicle": vehicle,
        "driver": driver,
        "workshop": workshop,
        "period": period,
        "uid": uid,
    }


@pytest.mark.django_db
class TestFixBatchC:
    def test_item1_exception_serializer_doc_numbers(self, c_setup):
        """Item 1: Document display info resolves human number for all supported document types."""
        company = c_setup["company"]
        branch = c_setup["branch"]
        vehicle = c_setup["vehicle"]
        driver = c_setup["driver"]

        # Fuel transaction
        fuel = FuelTransaction.objects.create(
            company=company,
            branch=branch,
            fuel_no="HQ-FUEL-9999",
            vehicle=vehicle,
            driver=driver,
            fuel_type="diesel",
            litres=Decimal("100.00"),
            rate_per_litre=Decimal("250.00"),
            total_cost=Decimal("25000.00"),
            odometer_km=Decimal("1100.0"),
            status=FuelStatus.DRAFT,
            transacted_at=timezone.now(),
        )

        # Check fuel display info for "fuel", "fuel_txn", "fuel_transaction"
        for ftype in ["fuel", "fuel_txn", "fuel_transaction"]:
            label, doc_no = get_document_display_info(ftype, fuel.id)
            assert doc_no == "HQ-FUEL-9999"
            assert "Fuel" in label

    def test_item2_exceptions_filtering_no_approval_rule(self, c_setup):
        """Item 2: OperationExceptionViewSet filters by exception_type and source_module."""
        company = c_setup["company"]
        branch = c_setup["branch"]
        user = c_setup["user"]

        # Create two exceptions of different types
        ex_rule = OperationException.objects.create(
            company=company,
            branch=branch,
            exception_type=ExceptionType.NO_APPROVAL_RULE,
            source_module=ExceptionSourceModule.FUEL,
            status="open",
            source_entity_id=uuid.uuid4(),
            source_entity_type="fuel",
        )
        ex_delay = OperationException.objects.create(
            company=company,
            branch=branch,
            exception_type=ExceptionType.DELAY,
            source_module=ExceptionSourceModule.OPERATIONS,
            status="open",
            source_entity_id=uuid.uuid4(),
            source_entity_type="trip",
        )

        factory = APIRequestFactory()
        view = OperationExceptionViewSet.as_view({"get": "list"})

        # Filter by exception_type=no_approval_rule
        req = factory.get("/api/v1/operations/exceptions/?exception_type=no_approval_rule")
        force_authenticate(req, user=user)
        res = view(req)
        ids = [e["id"] for e in res.data["results"]]
        assert str(ex_rule.id) in ids
        assert str(ex_delay.id) not in ids

        # Filter by source_module=fuel
        req_mod = factory.get("/api/v1/operations/exceptions/?source_module=fuel")
        force_authenticate(req_mod, user=user)
        res_mod = view(req_mod)
        ids_mod = [e["id"] for e in res_mod.data["results"]]
        assert str(ex_rule.id) in ids_mod
        assert str(ex_delay.id) not in ids_mod

    def test_item3_missing_approval_rule_uses_documents_own_module(self, c_setup):
        """Item 3: No Approval Rule exception uses document's own module (fuel -> FUEL)."""
        company = c_setup["company"]
        branch = c_setup["branch"]
        fuel_id = uuid.uuid4()

        handle_missing_approval_rule(
            company_id=company.id,
            branch_id=branch.id,
            document_type="fuel",
            document_id=fuel_id,
            amount=Decimal("15000.00"),
        )

        ex = OperationException.objects.filter(
            company=company,
            source_entity_id=fuel_id,
            exception_type=ExceptionType.NO_APPROVAL_RULE,
        ).first()
        assert ex is not None
        assert ex.source_module == ExceptionSourceModule.FUEL

    def test_item5_driver_cnic_duplicate_clear_error(self, c_setup):
        """Item 5: Driver duplicate CNIC in same company returns clear field validation error."""
        company = c_setup["company"]
        branch = c_setup["branch"]
        cnic_val = "12345-1234567-1"

        ser1 = DriverSerializer(data={
            "company": str(company.id),
            "home_branch": str(branch.id),
            "full_name": "First Driver",
            "employee_code": f"D1-{c_setup['uid']}",
            "cnic": cnic_val,
        })
        assert ser1.is_valid(), ser1.errors
        ser1.save()

        # Duplicate in same company
        ser2 = DriverSerializer(data={
            "company": str(company.id),
            "home_branch": str(branch.id),
            "full_name": "Second Driver",
            "employee_code": f"D2-{c_setup['uid']}",
            "cnic": cnic_val,
        })
        assert not ser2.is_valid()
        assert "cnic" in ser2.errors
        assert "already exists" in str(ser2.errors["cnic"][0])

    def test_item6_reject_job_card_with_inactive_service_category(self, c_setup):
        """Item 6: Reject create/update of a job card with an inactive service category."""
        company = c_setup["company"]
        workshop = c_setup["workshop"]
        vehicle = c_setup["vehicle"]

        inactive_cat = ServiceCategory.objects.create(
            code=f"SC-INACT-{c_setup['uid']}",
            name="Decommissioned Engine Overhaul",
            is_active=False,
        )

        # 1. Serializer rejects
        ser = RequestMaintenanceSerializer(data={
            "vehicle_id": str(vehicle.id),
            "workshop_id": str(workshop.id),
            "maintenance_type": "preventive",
            "problem": "Check oil and filters",
            "service_category_id": str(inactive_cat.id),
        })
        assert not ser.is_valid()
        assert "service_category_id" in ser.errors

        # 2. Service rejects with clear BusinessRuleViolation
        with pytest.raises(BusinessRuleViolation) as exc_info:
            request_maintenance(
                vehicle_id=vehicle.id,
                workshop_id=workshop.id,
                maintenance_type="preventive",
                problem="Check oil and filters",
                service_category_id=inactive_cat.id,
            )
        assert "inactive" in str(exc_info.value).lower()

    def test_item7_approve_fuel_entry_refreshes_vehicle_pnl_automatically(self, c_setup):
        """Item 7: Approve a fuel entry -> vehicle's P&L fuel cost includes it without manual recalculate."""
        company = c_setup["company"]
        branch = c_setup["branch"]
        vehicle = c_setup["vehicle"]
        driver = c_setup["driver"]
        period = c_setup["period"]
        user = c_setup["user"]

        # Initial metrics
        from apps.analytics.services.refresh_service import refresh_vehicle_period_metrics
        refresh_vehicle_period_metrics(company=company, period=period, vehicle=vehicle)
        initial_metrics = VehiclePeriodMetrics.objects.get(vehicle=vehicle, financial_period=period)
        assert initial_metrics.fuel_cost == Decimal("0.00")

        # Create fuel entry within period
        fuel_date = timezone.now().replace(day=15)
        fuel = FuelTransaction.objects.create(
            company=company,
            branch=branch,
            fuel_no=f"FUEL-AUTO-{c_setup['uid']}",
            vehicle=vehicle,
            driver=driver,
            fuel_type="diesel",
            litres=Decimal("120.00"),
            rate_per_litre=Decimal("250.00"),
            total_cost=Decimal("30000.00"),
            odometer_km=Decimal("1200.0"),
            status=FuelStatus.DRAFT,
            transacted_at=fuel_date,
        )

        from django.test import TestCase

        # Submit fuel (which auto-approves when no rule, publishing fuel_approved)
        with TestCase().captureOnCommitCallbacks(execute=True):
            submit_fuel_transaction(fuel.id, user=user)

        fuel.refresh_from_db()
        assert fuel.status == FuelStatus.APPROVED

        # Verify VehiclePeriodMetrics now includes the fuel cost automatically!
        refreshed_metrics = VehiclePeriodMetrics.objects.get(vehicle=vehicle, financial_period=period)
        assert refreshed_metrics.fuel_cost == Decimal("30000.00")
        assert refreshed_metrics.fuel_litres == Decimal("120.000")

    def test_item2_driver_cnic_global_search_prefix_and_unhyphenated(self, c_setup):
        """Global search / DriverViewSet search by CNIC prefix (e.g. 35202) and unhyphenated digits."""
        from apps.masterdata.api.views import DriverViewSet
        company = c_setup["company"]
        branch = c_setup["branch"]
        user = c_setup["user"]

        cnic_val = "35202-9876543-1"
        driver = Driver.objects.create(
            company=company,
            home_branch=branch,
            employee_code=f"DRV-CNIC-{c_setup['uid']}",
            full_name=f"CNIC Search Tester {c_setup['uid']}",
            cnic=cnic_val,
            status="active",
        )

        factory = APIRequestFactory()
        view = DriverViewSet.as_view({"get": "list"})

        # 1. Search by prefix "35202"
        req1 = factory.get("/api/v1/masterdata/drivers/?search=35202")
        force_authenticate(req1, user=user)
        res1 = view(req1)
        results1 = [d for d in res1.data.get("results", res1.data) if d["id"] == str(driver.id)]
        assert len(results1) == 1
        assert results1[0]["cnic"] == cnic_val

        # 2. Search by unhyphenated digits
        raw_digits = cnic_val.replace("-", "")
        req2 = factory.get(f"/api/v1/masterdata/drivers/?search={raw_digits}")
        force_authenticate(req2, user=user)
        res2 = view(req2)
        results2 = [d for d in res2.data.get("results", res2.data) if d["id"] == str(driver.id)]
        assert len(results2) == 1

        # 3. User with drivers:read permission can search drivers by CNIC
        driver_mgr = User.objects.create(
            full_name=f"Driver Manager {c_setup['uid']}",
            email=f"drivermgr.{c_setup['uid']}@test.com",
            status="active",
        )
        mgr_role, _ = Role.objects.get_or_create(code="ops_manager", defaults={"name": "Operations Manager"})
        UserRoleAssignment.objects.create(user=driver_mgr, role=mgr_role, company=company)
        req3 = factory.get("/api/v1/masterdata/drivers/?search=35202")
        force_authenticate(req3, user=driver_mgr)
        res3 = view(req3)
        assert res3.status_code == 200
        results3 = [d for d in res3.data.get("results", res3.data) if d["id"] == str(driver.id)]
        assert len(results3) == 1
