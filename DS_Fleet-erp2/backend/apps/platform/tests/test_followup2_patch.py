from datetime import date, datetime, timedelta
from decimal import Decimal
import uuid
import pytest
from django.utils import timezone
from rest_framework import status
from rest_framework.test import APIRequestFactory

from apps.costs.models import ExpenseCategory
from apps.costs.services import create_expense
from apps.maintenance.models import Tyre, TyreFitment
from apps.maintenance.services.tyre_service import fit_tyre, correct_fitment_odometer
from apps.maintenance.api.views import TyreViewSet
from apps.masterdata.models import (
    Contract,
    Customer,
    Location,
    RateCard,
    RateCardLine,
    Vehicle,
    VehicleType,
)
from apps.masterdata.services.vehicle_service import update_vehicle_odometer
from apps.masterdata.api.views import RateCardLineViewSet, RateCardViewSet, VehicleViewSet
from apps.operations.models import (
    Job,
    JobCharge,
    OperationException,
    RRR,
    RRRLine,
    Trip,
    ExceptionType,
    ExceptionStatus,
)
from apps.operations.tests.factories import TripFactory
from apps.operations.services.job_service import add_job_charge
from apps.platform.models import (
    ApprovalRequest,
    ApprovalRule,
    AuditLog,
    Department,
    FinancialPeriod,
    NumberSequence,
    Permission,
    Role,
    RolePermission,
    User,
    UserRoleAssignment,
)
from apps.platform.api.serializers import ApprovalRuleSerializer
from apps.platform.services.approval_service import act_on_approval
from apps.platform.tests.factories import CompanyFactory, BranchFactory, UserFactory
from core.exceptions import BusinessRuleViolation, PermissionDeniedError, custom_exception_handler


@pytest.fixture
def base_setup(db):
    company = CompanyFactory(code="CMP_F2", name="Test Logistics F2")
    branch = BranchFactory(company=company, code="DXB_F2", name="Dubai F2 Branch")
    user = UserFactory(
        email="test_super_f2@example.com",
        full_name="Super Admin F2",
        status="active",
    )
    super_admin_role, _ = Role.objects.get_or_create(code="super_admin", defaults={"name": "Super Admin"})
    UserRoleAssignment.objects.create(
        user=user,
        role=super_admin_role,
        company=company,
        valid_from=timezone.now().date(),
    )
    return {"company": company, "branch": branch, "user": user}


@pytest.mark.django_db
class TestFollowup2PatchSuite:
    """Comprehensive test suite for Follow-Up 2 Regression Patch items."""

    def test_55_add_manual_charge_resolves_missing_rate_with_postgres_audit_log(self, base_setup):
        """
        #55: Adding a freight charge to a job with an open MISSING_RATE exception
        auto-resolves the exception and writes AuditLog action 'resolve_exception'
        without violating PostgreSQL DB check constraint 'chk_audit_logs_action'.
        """
        company = base_setup["company"]
        branch = base_setup["branch"]
        user = base_setup["user"]

        customer = Customer.objects.create(company=company, customer_code="CUST_F55", name="Customer 55")
        contract = Contract.objects.create(company=company, customer=customer, contract_no="CNT-55", start_date=timezone.localdate())
        loc1 = Location.objects.create(company=company, name="Loc 1")
        loc2 = Location.objects.create(company=company, name="Loc 2")
        vtype, _ = VehicleType.objects.get_or_create(code="40TF_55", defaults={"name": "40 Ton Flatbed"})
        rrr = RRR.objects.create(
            company=company,
            branch=branch,
            customer=customer,
            contract=contract,
            rrr_no="HQ-RRR-0055",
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
            job_no="HQ-JOB-0055",
            pickup_location=loc1,
            delivery_location=loc2,
            status="new",
        )

        ex = OperationException.objects.create(
            company=company,
            branch=branch,
            job=job,
            exception_type=ExceptionType.MISSING_RATE,
            status=ExceptionStatus.OPEN,
            detected_at=timezone.now(),
        )

        charge = add_job_charge(
            job_id=job.id,
            charge_type="freight",
            quantity=Decimal("1.0"),
            rate=Decimal("1150.00"),
            description="Manual Freight Charge",
            user=user,
        )

        assert charge is not None
        assert charge.rate == Decimal("1150.00")

        # Exception auto-resolved
        ex.refresh_from_db()
        assert ex.status == ExceptionStatus.RESOLVED

        # AuditLog row exists with action='resolve_exception'
        audit = AuditLog.objects.filter(
            action="resolve_exception",
            entity_type="operation_exception",
            entity_id=ex.id,
        ).first()
        assert audit is not None
        assert "Auto-resolved upon adding charge" in str(audit.new_values)

    def test_56_exception_handler_sanitizes_raw_db_errors(self):
        """
        #56: Global exception handler strips table and constraint names
        from database errors, returning a clean user-safe error message.
        """
        from django.db import IntegrityError

        exc = IntegrityError('new row for relation "audit_logs" violates check constraint "chk_audit_logs_action"')
        response = custom_exception_handler(exc, {})
        assert response is not None
        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert "chk_audit_logs_action" not in response.data["error"]["message"]
        assert "relation" not in response.data["error"]["message"]
        assert "audit_logs" not in response.data["error"]["message"]
        assert "A data integrity rule" in response.data["error"]["message"]
        assert response.data["error"]["details"] is None

    def test_5_dispatcher_can_save_expense_with_expenses_write(self, base_setup):
        """
        #5: Dispatcher role has permission 'expenses:write' and can create an expense.
        """
        company = base_setup["company"]
        branch = base_setup["branch"]

        dispatcher_role, _ = Role.objects.get_or_create(code="dispatcher", defaults={"name": "Dispatcher"})
        perm, _ = Permission.objects.get_or_create(code="expenses:write", defaults={"module": "expenses", "action": "write"})
        RolePermission.objects.get_or_create(role=dispatcher_role, permission=perm)

        dispatcher_user = UserFactory(
            email="dispatcher_test@example.com",
            full_name="Bilal Dispatcher",
            status="active",
        )
        UserRoleAssignment.objects.create(
            user=dispatcher_user,
            role=dispatcher_role,
            company=company,
            branch=branch,
            valid_from=timezone.localdate() - timedelta(days=1),
        )

        NumberSequence.objects.create(
            company=company,
            branch=branch,
            document_type="expense",
            prefix="EXP-",
            next_number=1,
            padding=4,
            reset_policy="never",
        )

        cat = ExpenseCategory.objects.create(company=company, code="MEAL", name="Meals", requires_receipt=False)

        exp = create_expense(
            company_id=company.id,
            branch_id=branch.id,
            expense_date=timezone.localdate(),
            expense_category_id=cat.id,
            amount=Decimal("75.00"),
            user=dispatcher_user,
        )
        assert exp is not None
        assert exp.amount == Decimal("75.00")
        assert exp.created_by == dispatcher_user.id

    def test_51_and_50_approval_rule_serializer_validation(self, base_setup):
        """
        #51: Signatory role list for document type RRR allows Operations Manager (with rrr:write / approvals:write).
        #50: Inactive departments and Audit (AUD) department are rejected.
        """
        company = base_setup["company"]
        ops_role, _ = Role.objects.get_or_create(code="ops_manager", defaults={"name": "Operations Manager"})
        perm_rrr, _ = Permission.objects.get_or_create(code="rrr:write", defaults={"module": "rrr", "action": "write"})
        RolePermission.objects.get_or_create(role=ops_role, permission=perm_rrr)

        active_dept = Department.objects.create(company=company, code="OPS", name="Operations", status="active")
        inactive_dept = Department.objects.create(company=company, code="MGT", name="Management", status="inactive")
        audit_dept = Department.objects.create(company=company, code="AUD", name="Audit", status="active")

        # Valid rule for RRR with Operations Manager
        data_valid = {
            "company": str(company.id),
            "document_type": "rrr",
            "name": "RRR Approval Rule",
            "level": 1,
            "min_amount": "0.00",
            "max_amount": "100000.00",
            "approver_role": str(ops_role.id),
            "approver_type": "role",
            "status": "active",
        }
        serializer = ApprovalRuleSerializer(data=data_valid)
        assert serializer.is_valid(), serializer.errors

        # Invalid rule using inactive department
        data_inactive = {
            "company": str(company.id),
            "document_type": "rrr",
            "name": "RRR Inactive Dept Rule",
            "level": 1,
            "min_amount": "0.00",
            "max_amount": "100000.00",
            "approver_type": "department",
            "approver_department": str(inactive_dept.id),
            "status": "active",
        }
        serializer_inactive = ApprovalRuleSerializer(data=data_inactive)
        assert not serializer_inactive.is_valid()
        assert "inactive department" in str(serializer_inactive.errors).lower()

        # Invalid rule using Audit department
        data_audit = {
            "company": str(company.id),
            "document_type": "rrr",
            "name": "RRR Audit Dept Rule",
            "level": 1,
            "min_amount": "0.00",
            "max_amount": "100000.00",
            "approver_type": "department",
            "approver_department": str(audit_dept.id),
            "status": "active",
        }
        serializer_audit = ApprovalRuleSerializer(data=data_audit)
        assert not serializer_audit.is_valid()
        assert "audit department cannot be assigned" in str(serializer_audit.errors).lower()

    def test_19_active_rate_card_read_only_and_new_version(self, base_setup):
        """
        #19: Active rate card is read-only for lines.
        RateCardViewSet.new_version_action clones the active card and lines into a new draft.
        """
        company = base_setup["company"]
        user = base_setup["user"]

        customer = Customer.objects.create(company=company, customer_code="CUST_RC19", name="Customer 19")
        contract = Contract.objects.create(company=company, customer=customer, contract_no="CNT-19", start_date=timezone.localdate())
        rc = RateCard.objects.create(contract=contract, status="active", valid_from=timezone.localdate())
        vtype, _ = VehicleType.objects.get_or_create(code="40TF_19", defaults={"name": "40 Ton Flatbed"})
        line = RateCardLine.objects.create(rate_card=rc, vehicle_type=vtype, charge_type="freight", rate=Decimal("1100.00"))

        # Verify active card lines cannot be deleted
        factory = APIRequestFactory()
        view_line = RateCardLineViewSet()
        req_del = factory.delete(f"/api/v1/masterdata/rate-card-lines/{line.id}/")
        req_del.user = user
        view_line.request = req_del
        view_line.get_object = lambda: line
        with pytest.raises(PermissionDeniedError, match="Active rate cards are read-only"):
            view_line.destroy(req_del, pk=str(line.id))

        # Call new_version_action action on RateCardViewSet
        view_card = RateCardViewSet()
        req_clone = factory.post(f"/api/v1/masterdata/rate-cards/{rc.id}/new-version/", data={"valid_from": str(timezone.localdate() + timedelta(days=1))})
        req_clone.user = user
        view_card.request = req_clone
        view_card.get_object = lambda: rc
        response = view_card.new_version_action(req_clone, pk=str(rc.id))

        assert response.status_code == status.HTTP_201_CREATED
        new_card_id = response.data["id"]
        new_card = RateCard.objects.get(id=new_card_id)
        assert new_card.status == "draft"
        assert new_card.valid_from > rc.valid_from

        # Cloned lines check
        cloned_lines = RateCardLine.objects.filter(rate_card=new_card)
        assert cloned_lines.count() == 1
        assert cloned_lines.first().rate == Decimal("1100.00")

    def test_13_odometer_history_reads_existing_records(self, base_setup):
        """
        #13: Odometer history tab builds complete audit trail from existing records
        (AuditLog manual updates, Trip start/end, TyreFitment).
        """
        company = base_setup["company"]
        branch = base_setup["branch"]
        user = base_setup["user"]

        vtype, _ = VehicleType.objects.get_or_create(code="TRK_TYPE", defaults={"name": "Truck"})
        vehicle = Vehicle.objects.create(
            company=company,
            home_branch=branch,
            vehicle_type=vtype,
            unit_no="TRK-102",
            registration_no="REG-102",
            current_odometer_km=98000,
        )

        # 1. Tyre fitment via fit_tyre
        tyre = Tyre.objects.create(
            company=company,
            serial_no="MIC-TEST-01",
            brand="Michelin",
            size="295/80R22.5",
            status="in_stock",
        )
        fit_tyre(
            tyre_id=tyre.id,
            vehicle_id=vehicle.id,
            position="FR",
            installed_at=timezone.localdate() - timedelta(days=1),
            installed_km=Decimal("98535.0"),
            user=user,
        )

        # 2. Trip readings
        TripFactory(
            company=company,
            branch=branch,
            vehicle=vehicle,
            trip_no="HQ-TRP-0003",
            start_at=timezone.now() - timedelta(days=2),
            end_at=timezone.now() - timedelta(days=1),
            start_odometer_km=Decimal("97500.0"),
            end_odometer_km=Decimal("98000.0"),
            status="completed",
            dispatch__is_active=False,
        )

        # 3. Manual update via update_vehicle_odometer
        update_vehicle_odometer(vehicle.id, new_odometer_km=98600, user=user, reason="Manual update")

        factory = APIRequestFactory()
        view = VehicleViewSet()
        req = factory.get(f"/api/v1/masterdata/vehicles/{vehicle.id}/odometer-history/")
        req.user = user
        view.request = req
        view.get_object = lambda: vehicle

        res = view.odometer_history_action(req, pk=str(vehicle.id))
        assert res.status_code == status.HTTP_200_OK
        history = res.data
        assert len(history) >= 4  # manual update, trip start, trip end, tyre fitment
        readings = [float(h["odometer_km"]) for h in history]
        assert 98600.0 in readings
        assert 98535.0 in readings
        assert 98000.0 in readings
        assert 97500.0 in readings

    def test_10_tyre_history_includes_vehicle_user_and_corrections(self, base_setup):
        """
        #10: Tyre history returns vehicle unit number, user, and includes
        TyreFitmentOdometer corrections from AuditLog.
        """
        company = base_setup["company"]
        branch = base_setup["branch"]
        user = base_setup["user"]

        vtype, _ = VehicleType.objects.get_or_create(code="TRK_T10", defaults={"name": "Truck"})
        vehicle = Vehicle.objects.create(
            company=company,
            home_branch=branch,
            vehicle_type=vtype,
            unit_no="TRK-102",
            registration_no="REG-102",
        )
        tyre = Tyre.objects.create(
            company=company,
            serial_no="MIC-2026-0002",
            brand="Michelin",
            size="295/80R22.5",
            status="in_stock",
        )
        fitment = fit_tyre(
            tyre_id=tyre.id,
            vehicle_id=vehicle.id,
            position="FR",
            installed_at=timezone.localdate() - timedelta(days=3),
            installed_km=Decimal("98000.0"),
            user=user,
        )

        correct_fitment_odometer(
            fitment_id=fitment.id,
            new_installed_km=Decimal("98535.0"),
            reason="Corrected reading typo",
            user=user,
        )

        factory = APIRequestFactory()
        view = TyreViewSet()
        req = factory.get(f"/api/v1/maintenance/tyres/{tyre.id}/history/")
        req.user = user
        view.request = req
        view.get_object = lambda: tyre

        res = view.history(req, pk=str(tyre.id))
        assert res.status_code == status.HTTP_200_OK
        items = res.data
        assert len(items) >= 2  # Fitment event + correction event

        fitment_event = next(i for i in items if i.get("type") == "fitment")
        assert fitment_event["vehicle_unit_no"] == "TRK-102"
        assert fitment_event["user"] == (user.full_name or user.email)

        correction_event = next(i for i in items if i.get("type") == "odometer_correction")
        assert correction_event["old_odometer"] == 98000.0 or correction_event["new_odometer"] == 98535.0
        assert "Corrected reading typo" in correction_event["reason"]

    def test_44_act_on_approval_records_ip_on_self_override(self, base_setup):
        """
        #44: act_on_approval records client IP address on the self_override AuditLog entry.
        """
        company = base_setup["company"]
        branch = base_setup["branch"]
        user = base_setup["user"]

        super_admin_role = Role.objects.get(code="super_admin")
        perm_self, _ = Permission.objects.get_or_create(code="approvals:self_override", defaults={"module": "approvals", "action": "self_override"})
        RolePermission.objects.get_or_create(role=super_admin_role, permission=perm_self)

        ApprovalRule.objects.create(
            company=company,
            document_type="rrr",
            level=1,
            min_amount=Decimal("0.00"),
            max_amount=Decimal("100000.00"),
            approver_type="role",
            approver_role=super_admin_role,
            status="active",
        )

        req = ApprovalRequest.objects.create(
            company=company,
            branch=branch,
            document_type="rrr",
            document_id=uuid.uuid4(),
            amount=Decimal("5000.00"),
            status="pending",
            current_level=1,
            required_levels=1,
            requested_by=user,
        )

        # Act on approval with self_override=True and ip_address
        res = act_on_approval(
            request_id=req.id,
            action="approved",
            actor=user,
            comment="Emergency override approval",
            self_override=True,
            ip_address="192.168.1.105",
        )
        assert res.status == "approved"

        audit = AuditLog.objects.filter(
            action="self_override",
            entity_type="approval_request",
            entity_id=req.id,
        ).first()
        assert audit is not None
        assert audit.ip_address == "192.168.1.105"

    def test_46_closed_period_blocks_expense_creation(self, base_setup):
        """
        #46: Creating an expense in a closed financial period is strictly blocked.
        """
        company = base_setup["company"]
        branch = base_setup["branch"]
        user = base_setup["user"]

        past_date = timezone.localdate() - timedelta(days=90)
        FinancialPeriod.objects.create(
            company=company,
            fiscal_year=past_date.year,
            period_no=past_date.month,
            start_date=past_date - timedelta(days=10),
            end_date=past_date + timedelta(days=10),
            status="closed",
        )
        cat = ExpenseCategory.objects.create(company=company, code="C46", name="Category 46", requires_receipt=False)

        with pytest.raises(BusinessRuleViolation, match="closed"):
            create_expense(
                company_id=company.id,
                branch_id=branch.id,
                expense_date=past_date,
                expense_category_id=cat.id,
                amount=Decimal("250.00"),
                user=user,
            )
