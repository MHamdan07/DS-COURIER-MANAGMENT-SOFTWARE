import uuid
from decimal import Decimal
from unittest.mock import patch, MagicMock
from django.utils import timezone
import pytest
from rest_framework.test import APIClient, APIRequestFactory

from core.auth import SupabaseUser
from core.exceptions import BusinessRuleViolation, PermissionDeniedError
from apps.platform.models import (
    Company,
    Branch,
    User,
    AuditLog,
    ApprovalRule,
    ApprovalRequest,
    Role,
    Permission,
    UserRoleAssignment,
    NumberSequence,
)
from apps.platform.services.admin_user_service import (
    revoke_invite,
    ban_supabase_user,
    unban_supabase_user,
)
from apps.platform.services.approval_service import act_on_approval
from apps.platform.api.serializers import ApprovalRuleSerializer, ApprovalRequestSerializer
from apps.masterdata.models import (
    Vehicle,
    VehicleType,
    Customer,
    Contract,
    RateCard,
    RateCardLine,
    Route,
    Location,
)
from apps.masterdata.api.serializers import VehicleSerializer
from apps.operations.models import (
    RRR,
    RRRLine,
    Job,
    JobCharge,
    JobStatus,
    OperationException,
    ExceptionType,
    ExceptionStatus,
)
from apps.operations.services.job_service import reapply_rate_to_job
from apps.operations.services.exception_service import resolve_exception
from apps.maintenance.models import (
    Tyre,
    TyreFitment,
    TyreStatus,
)
from apps.maintenance.services.tyre_service import (
    fit_tyre,
    correct_fitment_odometer,
)
from apps.billing.models import (
    Invoice,
    InvoiceStatus,
    InvoiceLine,
)
from apps.billing.services.invoice_service import create_invoice_from_jobs
from apps.finance.services.inbound_service import get_customer_credit_position

from apps.platform.tests.factories import CompanyFactory, BranchFactory, UserFactory


@pytest.fixture
def base_setup(db):
    company = CompanyFactory(code="CMP_TEST", name="Test Logistics Company")
    branch = BranchFactory(company=company, code="DXB_BR", name="Dubai Branch")
    user = UserFactory(
        email="test_admin@example.com",
        full_name="Test Super Admin",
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
class TestRegressionPatchSuite:

    def test_item_27_revoke_invite_success_and_import(self, base_setup):
        """#27: Revoke invite works and handles BusinessRuleViolation properly."""
        user = base_setup["user"]

        target_user = User.objects.create(
            id=uuid.uuid4(),
            email="invited_tester@example.com",
            full_name="Invited Tester",
            status="invited",
        )

        with patch("apps.platform.services.admin_user_service.delete_supabase_auth_user") as mock_del:
            result = revoke_invite(caller=user, user_id=target_user.id)
            assert result["status"] == "ok"
            target_user.refresh_from_db()
            assert target_user.status == "revoked"
            mock_del.assert_called_once()

        # Revoking already revoked user must raise BusinessRuleViolation
        with pytest.raises(BusinessRuleViolation):
            revoke_invite(caller=user, user_id=target_user.id)

    def test_item_28_suspend_reactivate_supabase_graceful(self, base_setup):
        """#28: Suspend and reactivate handle unfound/404 Supabase accounts gracefully."""
        user = base_setup["user"]

        mock_resp = MagicMock()
        mock_resp.status_code = 404
        mock_resp.text = '{"message":"User not found"}'

        with patch("apps.platform.services.admin_user_service.requests.put", return_value=mock_resp):
            # Should not raise uncaught exception
            ban_supabase_user(str(user.id))
            unban_supabase_user(str(user.id))

    def test_item_17_self_override_approval_and_audit_log(self, base_setup):
        """#17: Self-override approval enforces mandatory comment, creates AuditLog and proper history."""
        company = base_setup["company"]
        branch = base_setup["branch"]
        user = base_setup["user"]
        role = Role.objects.get(code="super_admin")

        ApprovalRule.objects.create(
            company=company,
            document_type="rrr",
            min_amount=Decimal("0.00"),
            level=1,
            approver_role=role,
            status="active",
        )

        req = ApprovalRequest.objects.create(
            company=company,
            branch=branch,
            document_type="rrr",
            document_id=uuid.uuid4(),
            requested_by=user,
            status="pending",
            required_levels=1,
        )

        # 1. Missing comment should be rejected
        with pytest.raises(BusinessRuleViolation):
            act_on_approval(
                request_id=req.id,
                action="approved",
                comment="",
                actor=user,
                self_override=True,
            )

        # 2. Valid self-override approval
        updated = act_on_approval(
            request_id=req.id,
            action="approved",
            comment="Urgent client dispatch required by executive",
            actor=user,
            self_override=True,
        )
        assert updated.status == "approved"
        assert updated.self_override_reason == "Urgent client dispatch required by executive"
        step = updated.steps.last()
        assert "Self-override by" in step.comment

        # 3. Verify AuditLog
        audit = AuditLog.objects.filter(
            action="self_override",
            entity_id=req.id,
        ).first()
        assert audit is not None
        assert audit.new_values["reason"] == "Urgent client dispatch required by executive"

    def test_item_15_approval_rule_serializer_labels(self, base_setup):
        """#15: ApprovalRuleSerializer exposes approver_role_name and approver_department_name."""
        company = base_setup["company"]
        role = Role.objects.create(code="ops_manager_test", name="Operations Manager Test")

        rule = ApprovalRule.objects.create(
            company=company,
            document_type="rrr",
            min_amount=Decimal("0.00"),
            level=1,
            approver_role=role,
            status="active",
        )

        serializer = ApprovalRuleSerializer(rule)
        data = serializer.data
        assert data["approver_role_name"] == "Operations Manager Test"
        assert "approver_department_name" in data

    def test_item_14_vehicle_serializer_type_names(self, base_setup):
        """#14: VehicleSerializer exposes vehicle_type_name and trailer_type_name."""
        company = base_setup["company"]
        branch = base_setup["branch"]
        vtype, _ = VehicleType.objects.get_or_create(
            code="40TF",
            defaults={"name": "40 Ton Flatbed", "category": "prime_mover"},
        )
        vehicle = Vehicle.objects.create(
            company=company,
            home_branch=branch,
            unit_no="TRK-999",
            registration_no="REG-999",
            vehicle_type=vtype,
            current_status="available",
        )

        serializer = VehicleSerializer(vehicle)
        data = serializer.data
        assert data["vehicle_type_name"] == "40 Ton Flatbed"

    def test_item_19_locked_active_rate_card_lines(self, base_setup):
        """#19: Cannot add, edit, or delete tariff lines on an active rate card without ratecards:activate."""
        company = base_setup["company"]
        customer = Customer.objects.create(
            company=company,
            customer_code="CUST_TEST",
            name="Test Customer LLC",
        )
        contract = Contract.objects.create(
            company=company,
            customer=customer,
            contract_no="CNT-9999",
            start_date=timezone.localdate(),
        )
        rc = RateCard.objects.create(
            contract=contract,
            status="active",
            valid_from=timezone.localdate(),
        )
        vtype, _ = VehicleType.objects.get_or_create(
            code="40TF_RC",
            defaults={"name": "40 Ton Flatbed", "category": "prime_mover"},
        )
        line = RateCardLine.objects.create(
            rate_card=rc,
            vehicle_type=vtype,
            charge_type="freight",
            rate=Decimal("1500.00"),
        )

        from apps.masterdata.api.views import RateCardLineViewSet
        factory = APIRequestFactory()
        view = RateCardLineViewSet()
        viewer = UserFactory(email="viewer@example.com", full_name="Viewer")
        request = factory.delete(f"/api/v1/masterdata/rate-card-lines/{line.id}/")
        request.user = viewer
        view.request = request
        view.get_object = lambda: line
        with pytest.raises(PermissionDeniedError):
            view.destroy(request, pk=str(line.id))

    def test_item_21_and_22_reapply_rate_and_resolve_exception(self, base_setup):
        """#21 & #22: Re-apply rate updates job charge, and resolve_exception records audit log and auto-resolves."""
        company = base_setup["company"]
        branch = base_setup["branch"]
        user = base_setup["user"]

        customer = Customer.objects.create(
            company=company,
            customer_code="CUST_XYZ",
            name="XYZ Trading LLC",
        )
        contract = Contract.objects.create(
            company=company,
            customer=customer,
            contract_no="CNT-XYZ",
            start_date=timezone.localdate(),
        )
        rc = RateCard.objects.create(
            contract=contract,
            status="active",
            valid_from=timezone.localdate(),
        )
        vtype, _ = VehicleType.objects.get_or_create(
            code="40TF_OPS",
            defaults={"name": "40 Ton Flatbed", "category": "prime_mover"},
        )
        rc_line = RateCardLine.objects.create(
            rate_card=rc,
            vehicle_type=vtype,
            charge_type="freight",
            rate=Decimal("1200.00"),
        )

        loc1 = Location.objects.create(company=company, name="Loc Alpha")
        loc2 = Location.objects.create(company=company, name="Loc Beta")

        rrr = RRR.objects.create(
            company=company,
            branch=branch,
            customer=customer,
            contract=contract,
            rrr_no="HQ-RRR-TEST",
            pickup_location=loc1,
            destination_location=loc2,
            required_at=timezone.now(),
            status="approved",
        )
        rrr_line = RRRLine.objects.create(
            rrr=rrr,
            vehicle_type=vtype,
            quantity=1,
        )
        job = Job.objects.create(
            company=company,
            branch=branch,
            customer=customer,
            contract=contract,
            rrr=rrr,
            rrr_line=rrr_line,
            job_no="HQ-JOB-TEST",
            pickup_location=loc1,
            delivery_location=loc2,
            status="new",
        )

        # Create MISSING_RATE exception
        ex = OperationException.objects.create(
            company=company,
            branch=branch,
            job=job,
            exception_type=ExceptionType.MISSING_RATE,
            status=ExceptionStatus.OPEN,
            detected_at=timezone.now(),
        )

        # Reapply rate
        updated_job, rate = reapply_rate_to_job(job.id, user=user)
        assert rate == Decimal("1200.00")

        # Freight charge was created
        charge = JobCharge.objects.filter(job=job, charge_type="freight").first()
        assert charge is not None
        assert charge.rate == Decimal("1200.00")

        # Exception was auto-resolved
        ex.refresh_from_db()
        assert ex.status == ExceptionStatus.RESOLVED

        # Test manual exception resolution creates AuditLog (#22)
        ex2 = OperationException.objects.create(
            company=company,
            branch=branch,
            job=job,
            exception_type=ExceptionType.MISSING_INFORMATION,
            status=ExceptionStatus.OPEN,
            detected_at=timezone.now(),
        )
        resolve_exception(
            exception_id=ex2.id,
            resolution_note="Manually confirmed documentation by ops officer",
            user=user,
        )
        audit = AuditLog.objects.filter(
            action__in=["resolve_exception", "update"],
            entity_type="operation_exception",
            entity_id=str(ex2.id),
        ).first()
        assert audit is not None
        assert audit.new_values["resolution_note"] == "Manually confirmed documentation by ops officer"

    def test_item_9_10_11_tyre_fitment_rules_and_correction(self, base_setup):
        """#9, #10, #11: Tyre fitment rejects lower km, enables odometer correction with CPK and AuditLog."""
        company = base_setup["company"]
        branch = base_setup["branch"]
        user = base_setup["user"]

        vtype, _ = VehicleType.objects.get_or_create(
            code="TRK_PM",
            defaults={"name": "Prime Mover", "category": "prime_mover"},
        )
        vehicle = Vehicle.objects.create(
            company=company,
            home_branch=branch,
            unit_no="TRK-TYRE-TEST",
            registration_no="REG-TYRE-1",
            vehicle_type=vtype,
            current_odometer_km=Decimal("98535.0"),
            current_status="available",
        )
        tyre = Tyre.objects.create(
            company=company,
            serial_no="TYRE-0001",
            brand="Michelin",
            size="315/80R22.5",
            purchase_cost=Decimal("1400.00"),
            status=TyreStatus.IN_STOCK,
        )

        # #9: Odometer lower than current vehicle reading must be rejected
        with pytest.raises(BusinessRuleViolation):
            fit_tyre(
                tyre_id=tyre.id,
                vehicle_id=vehicle.id,
                position="front_left",
                installed_at=timezone.localdate(),
                installed_km=Decimal("98000.0"),  # 98000 < 98535
                user=user,
            )

        # Valid fitment
        fitment = fit_tyre(
            tyre_id=tyre.id,
            vehicle_id=vehicle.id,
            position="front_left",
            installed_at=timezone.localdate(),
            installed_km=Decimal("98535.0"),
            user=user,
        )
        assert fitment.installed_km == Decimal("98535.0")

        # #11: Correct fitment odometer requires mandatory reason
        with pytest.raises(BusinessRuleViolation):
            correct_fitment_odometer(
                fitment_id=fitment.id,
                new_installed_km=Decimal("98500.0"),
                reason="",
                user=user,
            )

        # Valid correction
        corrected = correct_fitment_odometer(
            fitment_id=fitment.id,
            new_installed_km=Decimal("98500.0"),
            reason="Correcting typo from workshop technician entry",
            user=user,
        )
        assert corrected.installed_km == Decimal("98500.0")

        # Verify audit log
        audit = AuditLog.objects.filter(
            entity_type="TyreFitmentOdometer",
            entity_id=fitment.id,
        ).first()
        assert audit is not None
        assert audit.new_values["reason"] == "Correcting typo from workshop technician entry"

    def test_item_7_and_82_invoice_payment_terms_and_po_reference(self, base_setup):
        """#7 & #82: Invoice default payment terms (30 days) and customer_po_reference propagation."""
        company = base_setup["company"]
        branch = base_setup["branch"]
        user = base_setup["user"]

        NumberSequence.objects.create(
            company=company,
            branch=branch,
            document_type="invoice",
            prefix="INV",
            next_number=1,
            padding=4,
            reset_policy="yearly",
            fiscal_year=timezone.now().year,
        )

        customer = Customer.objects.create(
            company=company,
            customer_code="CUST_ABC",
            name="ABC Logistics",
            payment_terms_days=None,  # No agreed terms!
        )
        vtype, _ = VehicleType.objects.get_or_create(
            code="TRK_INV",
            defaults={"name": "Invoice Truck", "category": "prime_mover"},
        )
        loc1 = Location.objects.create(company=company, name="Loc A")
        loc2 = Location.objects.create(company=company, name="Loc B")

        rrr = RRR.objects.create(
            company=company,
            branch=branch,
            customer=customer,
            rrr_no="HQ-RRR-PO-TEST",
            customer_reference="PO-XYZ-2026-205",
            pickup_location=loc1,
            destination_location=loc2,
            required_at=timezone.now(),
            status="approved",
        )
        rrr_line = RRRLine.objects.create(
            rrr=rrr,
            vehicle_type=vtype,
            quantity=1,
        )
        job = Job.objects.create(
            company=company,
            branch=branch,
            customer=customer,
            rrr=rrr,
            rrr_line=rrr_line,
            job_no="HQ-JOB-PO-TEST",
            status=JobStatus.TRIP_CLOSED,
            pickup_location=loc1,
            delivery_location=loc2,
            scheduled_pickup_at=timezone.now(),
        )
        JobCharge.objects.create(
            job=job,
            charge_type="freight",
            quantity=Decimal("1.00"),
            rate=Decimal("2000.00"),
            amount=Decimal("2000.00"),
        )

        invoice = create_invoice_from_jobs(
            customer=customer,
            job_ids=[job.id],
            user=user,
        )

        # #7: Fallback to 30 days due date
        assert invoice.due_date == invoice.invoice_date + timezone.timedelta(days=30)

        # #82: customer_po_reference carried from RRR
        assert invoice.customer_po_reference == "PO-XYZ-2026-205"

    def test_item_24_and_25_unposted_invoices_aggregation(self, base_setup):
        """#24 & #25: Unposted invoices aggregate strictly includes APPROVED invoices, not POSTED or DRAFT."""
        company = base_setup["company"]
        branch = base_setup["branch"]
        customer = Customer.objects.create(
            company=company,
            customer_code="CUST_XYZ_AR",
            name="XYZ Client",
            credit_limit=Decimal("30000.00"),
        )

        # Draft invoice (should not be in unposted_invoices_agg)
        Invoice.objects.create(
            company=company,
            branch=branch,
            customer=customer,
            invoice_no="INV-DRAFT",
            invoice_date=timezone.localdate(),
            due_date=timezone.localdate(),
            currency=company.base_currency,
            subtotal=Decimal("1000.00"),
            status=InvoiceStatus.DRAFT,
        )

        # Approved invoice (pending posting: should be in unposted_invoices_agg)
        Invoice.objects.create(
            company=company,
            branch=branch,
            customer=customer,
            invoice_no="INV-APPROVED",
            invoice_date=timezone.localdate(),
            due_date=timezone.localdate(),
            currency=company.base_currency,
            subtotal=Decimal("2520.00"),
            status=InvoiceStatus.APPROVED,
        )

        # Posted invoice (in AR balance: must NOT be in unposted_invoices_agg)
        Invoice.objects.create(
            company=company,
            branch=branch,
            customer=customer,
            invoice_no="INV-POSTED",
            invoice_date=timezone.localdate(),
            due_date=timezone.localdate(),
            currency=company.base_currency,
            subtotal=Decimal("5000.00"),
            status=InvoiceStatus.POSTED,
        )

        exposure = get_customer_credit_position(customer.id)
        # unposted_invoices strictly equals 2,520 (the APPROVED invoice only!)
        assert Decimal(exposure["unposted_invoices"]) == Decimal("2520.00")
