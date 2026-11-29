from datetime import date, datetime, timedelta, timezone as dt_timezone
from decimal import Decimal
import uuid
import pytest
from django.utils import timezone
from rest_framework import status
from rest_framework.test import APIClient

from apps.costs.models import Expense, ExpenseCategory
from apps.costs.services import create_expense, delete_expense, submit_expense, update_expense
from apps.maintenance.models import Tyre, TyreFitment
from apps.maintenance.services.tyre_service import fit_tyre
from apps.masterdata.models import (
    Contract,
    Customer,
    Location,
    RateCard,
    RateCardLine,
    Route,
    Vehicle,
    VehicleType,
)
from apps.masterdata.services.contract_rate_service import activate_rate_card, get_applicable_rate
from apps.operations.models import (
    Job,
    OperationException,
    RRR,
    RRRLine,
    Trip,
    ExceptionType,
    ExceptionStatus,
)
from apps.operations.api.serializers import TripSerializer
from apps.operations.tests.factories import TripFactory
from apps.platform.models import (
    ApprovalRequest,
    AuditLog,
    FinancialPeriod,
    NumberSequence,
    Role,
    UserRoleAssignment,
)
from apps.platform.api.serializers import AuditLogSerializer
from apps.platform.tests.factories import CompanyFactory, BranchFactory, UserFactory
from core.exceptions import BusinessRuleViolation, PermissionDeniedError
from core.middleware import set_current_request


@pytest.fixture
def base_setup(db):
    company = CompanyFactory(code="CMP_F3", name="Test Logistics F3")
    branch = BranchFactory(company=company, code="DXB_F3", name="Dubai F3 Branch")
    user = UserFactory(
        email="test_super_f3@example.com",
        full_name="Super Admin F3",
        status="active",
    )
    user.is_superuser = True
    user.save()
    super_admin_role, _ = Role.objects.get_or_create(code="super_admin", defaults={"name": "Super Admin"})
    UserRoleAssignment.objects.create(
        user=user,
        role=super_admin_role,
        company=company,
        valid_from=timezone.now().date(),
    )

    current_fy = timezone.now().year
    for doc_type in ["expense", "rrr", "job", "trip"]:
        NumberSequence.objects.create(
            company=company,
            branch=branch,
            document_type=doc_type,
            prefix=f"HQ-{doc_type.upper()[:3]}-",
            next_number=1,
            padding=4,
            reset_policy="yearly",
            fiscal_year=current_fy,
        )

    return {"company": company, "branch": branch, "user": user}


@pytest.mark.django_db
class TestFollowup3PatchSuite:
    """Automated tests for Follow-Up 3 Regression Patch items."""

    def test_57_clone_add_line_activate_old_version_expired(self, base_setup):
        """
        #57: New Version on an active rate card creates a draft clone, allows adding new lines,
        and upon activation, sets the preceding active card to expired with updated valid_to.
        """
        company = base_setup["company"]
        user = base_setup["user"]

        customer = Customer.objects.create(company=company, customer_code="CUST_XYZ", name="XYZ Trading LLC")
        contract = Contract.objects.create(company=company, customer=customer, contract_no="CTR-XYZ-001", start_date=timezone.localdate())
        loc1 = Location.objects.create(company=company, name="AQZ")
        loc2 = Location.objects.create(company=company, name="JAP")
        vtype, _ = VehicleType.objects.get_or_create(code="40TF", defaults={"name": "40 ton Flatbed"})

        route1 = Route.objects.create(company=company, route_code="RT-1", origin_location=loc1, destination_location=loc2)

        # Active version 1
        rc1 = RateCard.objects.create(
            contract=contract,
            status="active",
            valid_from=timezone.localdate() - timedelta(days=30),
        )
        RateCardLine.objects.create(
            rate_card=rc1,
            charge_type="freight",
            route=route1,
            vehicle_type=vtype,
            unit="per_trip",
            rate=Decimal("1000.00"),
        )

        # 1. Clone via new-version endpoint
        client = APIClient()
        client.force_authenticate(user=user)

        res = client.post(f"/api/v1/masterdata/rate-cards/{rc1.id}/new-version/", {}, format="json")
        assert res.status_code == status.HTTP_201_CREATED, res.data
        new_card_id = res.data["id"]

        rc2 = RateCard.objects.get(id=new_card_id)
        assert rc2.status == "draft"
        assert rc2.lines.count() == 1

        # 2. Add new tariff line to the draft
        loc3 = Location.objects.create(company=company, name="DXB_PORT")
        route2 = Route.objects.create(company=company, route_code="RT-2", origin_location=loc1, destination_location=loc3)
        RateCardLine.objects.create(
            rate_card=rc2,
            charge_type="freight",
            route=route2,
            vehicle_type=vtype,
            unit="per_trip",
            rate=Decimal("1150.00"),
        )
        assert rc2.lines.count() == 2

        # 3. Activate the new version via activate endpoint
        res_act = client.post(f"/api/v1/masterdata/rate-cards/{rc2.id}/activate/", {}, format="json")
        assert res_act.status_code == status.HTTP_200_OK

        rc2.refresh_from_db()
        assert rc2.status == "active"

        rc1.refresh_from_db()
        assert rc1.status == "expired"
        assert rc1.valid_to == rc2.valid_from - timedelta(days=1)

        # 4. Check applicable rate for the new lane
        found_rate = get_applicable_rate(
            contract_id=contract.id,
            charge_type="freight",
            vehicle_type_id=vtype.id,
            route_id=route2.id,
            date=rc2.valid_from,
        )
        assert found_rate == Decimal("1150.00")

    def test_43_audit_trail_target_entity_document_numbers(self, base_setup):
        """
        #43: Audit trail Target Entity displays document numbers rather than raw UUIDs.
        OperationException shows 'Missing Rate – HQ-JOB-0008', ApprovalRequest shows 'Approval – HQ-RRR-0009'.
        """
        company = base_setup["company"]
        branch = base_setup["branch"]
        user = base_setup["user"]

        customer = Customer.objects.create(company=company, customer_code="CUST_43", name="Customer 43")
        contract = Contract.objects.create(company=company, customer=customer, contract_no="CTR-43", start_date=timezone.localdate())
        loc1 = Location.objects.create(company=company, name="Loc 1")
        loc2 = Location.objects.create(company=company, name="Loc 2")
        vtype, _ = VehicleType.objects.get_or_create(code="VT_43", defaults={"name": "Truck 43"})

        rrr = RRR.objects.create(
            company=company,
            branch=branch,
            customer=customer,
            contract=contract,
            rrr_no="HQ-RRR-0009",
            pickup_location=loc1,
            destination_location=loc2,
            required_at=timezone.now(),
            status="submitted",
        )
        rrr_line = RRRLine.objects.create(rrr=rrr, vehicle_type=vtype, quantity=1)
        job = Job.objects.create(
            company=company,
            branch=branch,
            customer=customer,
            contract=contract,
            rrr=rrr,
            rrr_line=rrr_line,
            job_no="HQ-JOB-0008",
            pickup_location=loc1,
            delivery_location=loc2,
            status="pending",
        )

        # Create OperationException
        op_ex = OperationException.objects.create(
            company=company,
            branch=branch,
            job=job,
            exception_type=ExceptionType.MISSING_RATE.value,
            status=ExceptionStatus.OPEN.value,
        )
        audit_ex = AuditLog.objects.create(
            company=company,
            branch=branch,
            user=user,
            action="create",
            entity_type="OperationException",
            entity_id=op_ex.id,
            new_values={"status": "open"},
        )

        # Create ApprovalRequest
        appr_req = ApprovalRequest.objects.create(
            company=company,
            branch=branch,
            document_type="rrr",
            document_id=rrr.id,
            status="pending",
            requested_by=user,
            required_levels=1,
        )
        audit_appr = AuditLog.objects.create(
            company=company,
            branch=branch,
            user=user,
            action="create",
            entity_type="ApprovalRequest",
            entity_id=appr_req.id,
            new_values={"status": "pending"},
        )

        ser_ex = AuditLogSerializer(audit_ex).data
        ser_appr = AuditLogSerializer(audit_appr).data

        assert ser_ex["document_number"] == "Missing Rate – HQ-JOB-0008"
        assert ser_appr["document_number"] == "Approval – HQ-RRR-0009"

    def test_44_resolve_exception_records_ip_and_user_agent(self, base_setup):
        """
        #44: Custom audit actions like resolve_exception record client IP address and user agent.
        """
        company = base_setup["company"]
        branch = base_setup["branch"]
        user = base_setup["user"]

        loc1 = Location.objects.create(company=company, name="Loc 1")
        loc2 = Location.objects.create(company=company, name="Loc 2")
        vtype, _ = VehicleType.objects.get_or_create(code="VT_44", defaults={"name": "Truck 44"})
        customer = Customer.objects.create(company=company, customer_code="CUST_44", name="Customer 44")
        contract = Contract.objects.create(company=company, customer=customer, contract_no="CTR-44", start_date=timezone.localdate())
        rrr = RRR.objects.create(
            company=company,
            branch=branch,
            customer=customer,
            contract=contract,
            rrr_no="HQ-RRR-0044",
            pickup_location=loc1,
            destination_location=loc2,
            required_at=timezone.now(),
            status="submitted",
        )
        rrr_line = RRRLine.objects.create(rrr=rrr, vehicle_type=vtype, quantity=1)
        job = Job.objects.create(
            company=company,
            branch=branch,
            customer=customer,
            contract=contract,
            rrr=rrr,
            rrr_line=rrr_line,
            job_no="HQ-JOB-0044",
            pickup_location=loc1,
            delivery_location=loc2,
            status="pending",
        )

        op_ex = OperationException.objects.create(
            company=company,
            branch=branch,
            job=job,
            exception_type=ExceptionType.MISSING_RATE.value,
            status=ExceptionStatus.OPEN.value,
        )

        client = APIClient()
        client.force_authenticate(user=user)

        res = client.post(
            f"/api/v1/operations/exceptions/{op_ex.id}/resolve/",
            {"resolution_note": "Resolved manually by dispatcher"},
            format="json",
            REMOTE_ADDR="192.168.1.105",
            HTTP_USER_AGENT="Mozilla/5.0 (Windows NT 10.0; Win64)",
        )
        assert res.status_code == status.HTTP_200_OK

        log = AuditLog.objects.filter(entity_id=op_ex.id, action="resolve_exception").latest("created_at")
        assert log.ip_address == "192.168.1.105"
        assert "Mozilla/5.0" in log.new_values.get("user_agent", "")

    def test_46_expense_date_window_and_closed_period_blocked(self, base_setup):
        """
        #46: Expenses outside actual or planned trip windows trigger warning / control flag,
        while expenses in a closed financial period are strictly blocked.
        """
        company = base_setup["company"]
        branch = base_setup["branch"]
        user = base_setup["user"]

        category = ExpenseCategory.objects.create(company=company, name="Toll", code="TOLL")

        # Create closed period for September 2026
        FinancialPeriod.objects.create(
            company=company,
            fiscal_year=2026,
            period_no=9,
            start_date=date(2026, 9, 1),
            end_date=date(2026, 9, 30),
            status="closed",
        )
        # Create open period for October 2026
        FinancialPeriod.objects.create(
            company=company,
            fiscal_year=2026,
            period_no=10,
            start_date=date(2026, 10, 1),
            end_date=date(2026, 10, 31),
            status="open",
        )

        customer = Customer.objects.create(company=company, customer_code="CUST_46", name="Customer 46")
        contract = Contract.objects.create(company=company, customer=customer, contract_no="CTR-46", start_date=timezone.localdate())
        loc1 = Location.objects.create(company=company, name="Loc 1")
        loc2 = Location.objects.create(company=company, name="Loc 2")
        vtype, _ = VehicleType.objects.get_or_create(code="VT_46", defaults={"name": "Truck 46"})
        rrr = RRR.objects.create(
            company=company,
            branch=branch,
            customer=customer,
            contract=contract,
            rrr_no="HQ-RRR-0046",
            pickup_location=loc1,
            destination_location=loc2,
            required_at=timezone.now(),
            status="approved",
        )
        rrr_line = RRRLine.objects.create(rrr=rrr, vehicle_type=vtype, quantity=1)
        job = Job.objects.create(
            company=company,
            branch=branch,
            customer=customer,
            contract=contract,
            rrr=rrr,
            rrr_line=rrr_line,
            job_no="HQ-JOB-0046",
            pickup_location=loc1,
            delivery_location=loc2,
            status="dispatched",
        )
        trip = TripFactory(
            company=company,
            branch=branch,
            job=job,
            trip_no="HQ-TRP-0046",
            status="dispatched",
        )
        trip.dispatch.planned_departure_at = datetime(2026, 10, 13, 8, 0, tzinfo=dt_timezone.utc)
        trip.dispatch.eta_at = datetime(2026, 10, 14, 18, 0, tzinfo=dt_timezone.utc)
        trip.dispatch.save()

        trip_ser = TripSerializer(trip).data
        assert trip_ser["planned_departure_at"] is not None
        assert trip_ser["planned_delivery_at"] is not None

        # 1. Closed period expense blocked
        with pytest.raises(BusinessRuleViolation) as exc:
            create_expense(
                company_id=company.id,
                branch_id=branch.id,
                expense_date=date(2026, 9, 25),
                expense_category_id=category.id,
                amount=Decimal("150.00"),
                trip_id=trip.id,
                user=user,
            )
        assert "financial period" in str(exc.value).lower() and "closed" in str(exc.value).lower()

        # 2. Outside planned window expense in open period creates successfully (warning handled on UI/control flag)
        exp = create_expense(
            company_id=company.id,
            branch_id=branch.id,
            expense_date=date(2026, 10, 10),
            expense_category_id=category.id,
            amount=Decimal("150.00"),
            trip_id=trip.id,
            user=user,
        )
        assert exp.status == "draft"
        assert exp.amount == Decimal("150.00")

    def test_59_draft_expense_edit_and_delete_with_audit(self, base_setup):
        """
        #59: A draft expense can be edited and deleted by the creator or user with expenses:write,
        logging actions in AuditLog. After submit, deletion is forbidden.
        """
        company = base_setup["company"]
        branch = base_setup["branch"]
        user = base_setup["user"]

        category = ExpenseCategory.objects.create(company=company, name="Fuel Toll", code="TOLL_59")

        expense = create_expense(
            company_id=company.id,
            branch_id=branch.id,
            expense_date=timezone.localdate(),
            expense_category_id=category.id,
            amount=Decimal("200.00"),
            description="Initial Draft",
            user=user,
        )
        assert expense.status == "draft"

        # Edit draft via update_expense
        updated = update_expense(
            expense_id=expense.id,
            data={"amount": Decimal("250.00"), "description": "Updated Draft"},
            user=user,
        )
        assert updated.amount == Decimal("250.00")
        assert updated.description == "Updated Draft"

        update_log = AuditLog.objects.filter(entity_id=expense.id, action="update").latest("created_at")
        assert update_log is not None

        # Delete draft via API client
        client = APIClient()
        client.force_authenticate(user=user)

        res_del = client.delete(f"/api/v1/costs/expenses/{expense.id}/")
        assert res_del.status_code == status.HTTP_204_NO_CONTENT
        assert not Expense.objects.filter(id=expense.id).exists()

        del_log = AuditLog.objects.filter(entity_id=expense.id, action="delete").latest("created_at")
        assert del_log is not None
        assert del_log.old_values.get("status") == "draft"

        # Create another and submit: deletion must fail with 400/422
        exp2 = create_expense(
            company_id=company.id,
            branch_id=branch.id,
            expense_date=timezone.localdate(),
            expense_category_id=category.id,
            amount=Decimal("300.00"),
            user=user,
        )
        submit_expense(exp2.id, user=user)
        exp2.refresh_from_db()
        assert exp2.status != "draft"

        res_del_fail = client.delete(f"/api/v1/costs/expenses/{exp2.id}/")
        assert res_del_fail.status_code in [status.HTTP_400_BAD_REQUEST, status.HTTP_422_UNPROCESSABLE_ENTITY]

    def test_10_tyre_history_returns_correction_event_row(self, base_setup):
        """
        #10: Tyre history returns separate correction event row and preserves the initial fitment reading.
        """
        company = base_setup["company"]
        branch = base_setup["branch"]
        user = base_setup["user"]

        vtype, _ = VehicleType.objects.get_or_create(code="TRK_10", defaults={"name": "Truck 10"})
        vehicle = Vehicle.objects.create(
            company=company,
            home_branch=branch,
            vehicle_type=vtype,
            unit_no="TRK-102",
        )
        tyre = Tyre.objects.create(
            company=company,
            serial_no="MIC-2026-0002",
            brand="Michelin",
            size="315/80 R22.5",
            status="in_stock",
        )
        fitment = fit_tyre(
            tyre_id=tyre.id,
            vehicle_id=vehicle.id,
            position="FR",
            installed_at=timezone.localdate() - timedelta(days=2),
            installed_km=Decimal("98000.0"),
            user=user,
        )

        client = APIClient()
        client.force_authenticate(user=user)

        res_corr = client.post(
            f"/api/v1/maintenance/tyre-fitments/{fitment.id}/correct-odometer/",
            {"corrected_km": 98535.0, "reason": "Data entry typo corrected to match vehicle odometer"},
            format="json",
        )
        assert res_corr.status_code == status.HTTP_200_OK

        # Call history endpoint
        res_hist = client.get(f"/api/v1/maintenance/tyres/{tyre.id}/history/")
        assert res_hist.status_code == status.HTTP_200_OK
        items = res_hist.data

        # Verify initial fitment row shows 98000.0
        fitment_row = next(i for i in items if i["type"] == "fitment")
        assert fitment_row["installed_km"] == 98000.0

        # Verify separate correction event row shows 98000 -> 98535
        corr_row = next(i for i in items if i["type"] in ["correction", "odometer_correction"])
        assert corr_row["old_km"] == 98000.0
        assert corr_row["new_km"] == 98535.0
        assert "Data entry typo corrected" in corr_row["reason"]
