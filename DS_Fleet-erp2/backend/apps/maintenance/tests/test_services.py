import datetime
from decimal import Decimal
from unittest.mock import patch
import pytest
from django.utils import timezone
from core.exceptions import BusinessRuleViolation, NotFoundError, PermissionDeniedError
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
from apps.masterdata.models import Incident, Vehicle
from apps.masterdata.tests.factories import LocationFactory, VehicleFactory, VendorFactory
from apps.operations.models import Dispatch, Trip
from apps.maintenance.models import (
    AssetType,
    DepreciationEntry,
    DepreciationMethod,
    MaintenanceJob,
    MaintenanceJobStatus,
    MaintenancePlan,
    MaintenanceSchedule,
    MaintenanceType,
    Part,
    PartCategory,
    PurchaseRequest,
    PurchaseRequestLine,
    PurchaseRequestStatus,
    Requisition,
    RequisitionLine,
    RequisitionStatus,
    ScheduleStatus,
    ServiceCategory,
    StockBalance,
    StockLocation,
    StockMovement,
    StockMovementType,
    Tyre,
    TyreFitment,
    TyreRetread,
    TyreRetreadStatus,
    TyreStatus,
    VehicleAssetBook,
    VehicleAssetStatus,
    Workshop,
    WorkshopType,
)
from apps.maintenance.services import (
    add_external_service,
    add_maintenance_labour,
    add_workshop_capability,
    cancel_maintenance,
    complete_maintenance,
    create_workshop,
    dispose_vehicle,
    fit_tyre,
    generate_maintenance_schedules,
    get_low_stock,
    get_tyre_cost_per_km,
    handle_maintenance_approval_decision,
    handle_purchase_approval_decision,
    handle_requisition_approval_decision,
    issue_requisition,
    post_stock_movement,
    receive_purchase_request,
    receive_retread,
    record_vehicle_replacement,
    refresh_maintenance_schedules,
    remove_tyre,
    remove_workshop_capability,
    request_maintenance,
    run_depreciation,
    scrap_tyre,
    start_maintenance,
    submit_purchase_request,
    submit_requisition,
)


def setup_test_sequences(company, branch):
    for doc_type, prefix in [
        ("job_card", f"{branch.code}-JC"),
        ("requisition", f"{branch.code}-REQ"),
        ("purchase_request", f"{branch.code}-PR"),
        ("stock_movement", f"{branch.code}-SM"),
    ]:
        NumberSequence.objects.get_or_create(
            company=company,
            branch=branch,
            document_type=doc_type,
            fiscal_year=timezone.now().year,
            defaults={
                "prefix": prefix,
                "padding": 4,
                "reset_policy": "yearly",
                "next_number": 1,
            },
        )


@pytest.mark.django_db
class TestInventoryService:
    def test_moving_average_calculation(self):
        """Moving average test: 10 @ 100 + 10 @ 120 -> 110"""
        company = CompanyFactory()
        branch = BranchFactory(company=company)
        setup_test_sequences(company, branch)

        category = PartCategory.objects.create(
            code="CAT-TEST",
            name="Test Category",
            category_group="spare_parts",
        )
        part = Part.objects.create(
            company=company,
            part_no="PART-001",
            name="Filter",
            part_category=category,
            unit_of_measure="pcs",
        )
        location = StockLocation.objects.create(
            company=company,
            branch=branch,
            name="Central Store",
        )

        # 1. Receipt: 10 @ 100
        mov1 = post_stock_movement(
            part_id=part.id,
            stock_location_id=location.id,
            movement_type=StockMovementType.RECEIPT,
            quantity=Decimal("10.000"),
            unit_cost=Decimal("100.0000"),
        )
        balance = StockBalance.objects.get(part=part, stock_location=location)
        assert balance.quantity_on_hand == Decimal("10.000")
        assert balance.average_unit_cost == Decimal("100.0000")

        # 2. Receipt: 10 @ 120 -> Expected average = (10*100 + 10*120)/20 = 2200/20 = 110
        mov2 = post_stock_movement(
            part_id=part.id,
            stock_location_id=location.id,
            movement_type=StockMovementType.RECEIPT,
            quantity=Decimal("10.000"),
            unit_cost=Decimal("120.0000"),
        )
        balance.refresh_from_db()
        assert balance.quantity_on_hand == Decimal("20.000")
        assert balance.average_unit_cost == Decimal("110.0000")

    def test_over_issue_refused(self):
        """Over-issue is refused when requested quantity exceeds quantity on hand"""
        company = CompanyFactory()
        branch = BranchFactory(company=company)
        setup_test_sequences(company, branch)

        category = PartCategory.objects.create(code="CAT-2", name="C2", category_group="spare_parts")
        part = Part.objects.create(company=company, part_no="P2", name="Bolt", part_category=category, unit_of_measure="pcs")
        location = StockLocation.objects.create(company=company, branch=branch, name="Store 2")

        post_stock_movement(
            part_id=part.id,
            stock_location_id=location.id,
            movement_type=StockMovementType.RECEIPT,
            quantity=Decimal("10.000"),
            unit_cost=Decimal("50.0000"),
        )

        with pytest.raises(BusinessRuleViolation) as exc_info:
            post_stock_movement(
                part_id=part.id,
                stock_location_id=location.id,
                movement_type=StockMovementType.ISSUE,
                quantity=Decimal("15.000"),
            )
        assert "Insufficient stock on hand" in str(exc_info.value)

    def test_negative_adjustment_and_scrap_require_reason(self):
        company = CompanyFactory()
        branch = BranchFactory(company=company)
        setup_test_sequences(company, branch)

        category = PartCategory.objects.create(code="CAT-3", name="C3", category_group="spare_parts")
        part = Part.objects.create(company=company, part_no="P3", name="Oil", part_category=category, unit_of_measure="L")
        location = StockLocation.objects.create(company=company, branch=branch, name="Store 3")

        post_stock_movement(
            part_id=part.id,
            stock_location_id=location.id,
            movement_type=StockMovementType.RECEIPT,
            quantity=Decimal("10.000"),
            unit_cost=Decimal("25.0000"),
        )

        # Scrap without reason should fail
        with pytest.raises(BusinessRuleViolation):
            post_stock_movement(
                part_id=part.id,
                stock_location_id=location.id,
                movement_type=StockMovementType.SCRAP,
                quantity=Decimal("2.000"),
                reason=None,
            )

        # Negative adjustment exceeding stock on hand should fail
        with pytest.raises(BusinessRuleViolation):
            post_stock_movement(
                part_id=part.id,
                stock_location_id=location.id,
                movement_type=StockMovementType.ADJUSTMENT,
                quantity=Decimal("-15.000"),
                reason="Audit discrepancy",
            )

    def test_requisition_and_purchase_flow(self):
        company = CompanyFactory()
        branch = BranchFactory(company=company)
        setup_test_sequences(company, branch)

        category = PartCategory.objects.create(code="CAT-4", name="C4", category_group="spare_parts")
        part = Part.objects.create(company=company, part_no="P4", name="Gasket", part_category=category, unit_of_measure="pcs")
        location = StockLocation.objects.create(company=company, branch=branch, name="Store 4")
        vendor = VendorFactory(company=company, vendor_type="supplier")

        # Purchase Request
        pr = PurchaseRequest.objects.create(
            company=company,
            branch=branch,
            pr_no="PR-001",
            vendor=vendor,
            total_amount=Decimal("0.00"),
        )
        line = PurchaseRequestLine.objects.create(
            purchase_request=pr,
            part=part,
            quantity=Decimal("50.000"),
            unit_cost=Decimal("10.0000"),
        )

        # Submit PR (auto-approves since no rule)
        pr = submit_purchase_request(pr.id)
        assert pr.status == PurchaseRequestStatus.APPROVED
        assert pr.total_amount == Decimal("500.00")

        # Receive PR into store
        receive_purchase_request(
            pr_id=pr.id,
            stock_location_id=location.id,
            lines_data=[{"purchase_request_line_id": line.id, "quantity": Decimal("50.000")}],
        )
        pr.refresh_from_db()
        assert pr.status == PurchaseRequestStatus.RECEIVED

        balance = StockBalance.objects.get(part=part, stock_location=location)
        assert balance.quantity_on_hand == Decimal("50.000")

        # Requisition
        req = Requisition.objects.create(
            company=company,
            branch=branch,
            requisition_no="REQ-001",
            stock_location=location,
        )
        req_line = RequisitionLine.objects.create(
            requisition=req,
            part=part,
            quantity_requested=Decimal("20.000"),
        )

        # Submit requisition
        req = submit_requisition(req.id)
        assert req.status == RequisitionStatus.APPROVED

        # Issue partial: 10
        req = issue_requisition(
            requisition_id=req.id,
            lines_data=[{"requisition_line_id": req_line.id, "quantity": Decimal("10.000")}],
        )
        assert req.status == RequisitionStatus.APPROVED

        # Issue remaining: 10 -> status becomes issued
        req = issue_requisition(
            requisition_id=req.id,
            lines_data=[{"requisition_line_id": req_line.id, "quantity": Decimal("10.000")}],
        )
        assert req.status == RequisitionStatus.ISSUED

        balance.refresh_from_db()
        assert balance.quantity_on_hand == Decimal("30.000")

    def test_negative_adjustment_refused_without_inventory_adjust_permission(self):
        """Negative stock adjustment refused without inventory:adjust permission"""
        company = CompanyFactory()
        branch = BranchFactory(company=company)
        setup_test_sequences(company, branch)

        category = PartCategory.objects.create(
            code="CAT-ADJ",
            name="Adj Category",
            category_group="spare_parts",
        )
        part = Part.objects.create(
            company=company,
            part_no="PART-ADJ",
            name="Filter Adj",
            part_category=category,
            unit_of_measure="pcs",
        )
        location = StockLocation.objects.create(
            company=company,
            branch=branch,
            name="Adjust Store",
        )
        post_stock_movement(
            part_id=part.id,
            stock_location_id=location.id,
            movement_type=StockMovementType.RECEIPT,
            quantity=Decimal("10.000"),
            unit_cost=Decimal("50.0000"),
        )

        user = UserFactory()
        role, _ = Role.objects.get_or_create(code="warehouse_clerk", defaults={"name": "Warehouse Clerk"})
        UserRoleAssignment.objects.create(
            user=user,
            role=role,
            company=company,
            branch=branch,
            valid_from=timezone.now().date(),
        )
        inv_write, _ = Permission.objects.get_or_create(
            code="inventory:write", defaults={"module": "inventory", "action": "write"}
        )
        RolePermission.objects.get_or_create(role=role, permission=inv_write)

        # User lacks inventory:adjust -> negative adjustment must be refused
        with pytest.raises(PermissionDeniedError) as exc_info:
            post_stock_movement(
                part_id=part.id,
                stock_location_id=location.id,
                movement_type=StockMovementType.ADJUSTMENT,
                quantity=Decimal("-2.000"),
                reason="Damaged stock in transit",
                user=user,
            )
        assert "inventory:adjust" in str(exc_info.value)

        # Grant inventory:adjust -> negative adjustment succeeds
        inv_adjust, _ = Permission.objects.get_or_create(
            code="inventory:adjust", defaults={"module": "inventory", "action": "adjust"}
        )
        RolePermission.objects.get_or_create(role=role, permission=inv_adjust)

        mov = post_stock_movement(
            part_id=part.id,
            stock_location_id=location.id,
            movement_type=StockMovementType.ADJUSTMENT,
            quantity=Decimal("-2.000"),
            reason="Damaged stock in transit",
            user=user,
        )
        assert mov.movement_type == StockMovementType.ADJUSTMENT

        balance = StockBalance.objects.get(part=part, stock_location=location)
        assert balance.quantity_on_hand == Decimal("8.000")

    def test_requisition_partial_issue_keeps_status_approved_until_fully_issued(self):
        """Requisition partial issue keeps status 'approved' until fully issued"""
        company = CompanyFactory()
        branch = BranchFactory(company=company)
        setup_test_sequences(company, branch)

        category = PartCategory.objects.create(
            code="CAT-REQ-PARTIAL",
            name="Req Category",
            category_group="spare_parts",
        )
        part = Part.objects.create(
            company=company,
            part_no="PART-REQ-P",
            name="Brake Pad",
            part_category=category,
            unit_of_measure="set",
        )
        location = StockLocation.objects.create(
            company=company,
            branch=branch,
            name="Store Partial",
        )
        post_stock_movement(
            part_id=part.id,
            stock_location_id=location.id,
            movement_type=StockMovementType.RECEIPT,
            quantity=Decimal("50.000"),
            unit_cost=Decimal("100.0000"),
        )

        req = Requisition.objects.create(
            company=company,
            branch=branch,
            requisition_no="REQ-PARTIAL-01",
            stock_location=location,
        )
        line = RequisitionLine.objects.create(
            requisition=req,
            part=part,
            quantity_requested=Decimal("20.000"),
        )

        # Submit -> Approved
        req = submit_requisition(req.id)
        assert req.status == RequisitionStatus.APPROVED

        # 1st Partial issue: 5 units -> stays approved
        req = issue_requisition(
            requisition_id=req.id,
            lines_data=[{"requisition_line_id": line.id, "quantity": Decimal("5.000")}],
        )
        assert req.status == RequisitionStatus.APPROVED
        line.refresh_from_db()
        assert line.quantity_issued == Decimal("5.000")

        # 2nd Partial issue: 10 units -> stays approved
        req = issue_requisition(
            requisition_id=req.id,
            lines_data=[{"requisition_line_id": line.id, "quantity": Decimal("10.000")}],
        )
        assert req.status == RequisitionStatus.APPROVED
        line.refresh_from_db()
        assert line.quantity_issued == Decimal("15.000")

        # 3rd Final issue: remaining 5 units -> transitions to ISSUED
        req = issue_requisition(
            requisition_id=req.id,
            lines_data=[{"requisition_line_id": line.id, "quantity": Decimal("5.000")}],
        )
        assert req.status == RequisitionStatus.ISSUED
        line.refresh_from_db()
        assert line.quantity_issued == Decimal("20.000")

        balance = StockBalance.objects.get(part=part, stock_location=location)
        assert balance.quantity_on_hand == Decimal("30.000")


@pytest.mark.django_db
class TestTyreService:
    def test_tyre_fitting_and_duplicate_position_refused(self):
        """Second tyre on the same position refused"""
        company = CompanyFactory()
        branch = BranchFactory(company=company)
        vehicle = VehicleFactory(company=company, home_branch=branch, current_odometer_km=Decimal("10000.0"))

        tyre1 = Tyre.objects.create(
            company=company,
            serial_no="TYRE-001",
            brand="Michelin",
            size="295/80R22.5",
            status=TyreStatus.IN_STOCK,
            purchase_cost=Decimal("1200.00"),
        )
        tyre2 = Tyre.objects.create(
            company=company,
            serial_no="TYRE-002",
            brand="Bridgestone",
            size="295/80R22.5",
            status=TyreStatus.IN_STOCK,
            purchase_cost=Decimal("1100.00"),
        )

        # Fit tyre 1 on position FL
        fit1 = fit_tyre(
            tyre_id=tyre1.id,
            vehicle_id=vehicle.id,
            position="FL",
            installed_at=timezone.now().date(),
            installed_km=Decimal("10000.0"),
        )
        tyre1.refresh_from_db()
        assert tyre1.status == TyreStatus.FITTED
        assert tyre1.current_position == "FL"

        # Fitting tyre 2 on position FL must fail
        with pytest.raises(BusinessRuleViolation) as exc_info:
            fit_tyre(
                tyre_id=tyre2.id,
                vehicle_id=vehicle.id,
                position="FL",
                installed_at=timezone.now().date(),
                installed_km=Decimal("10000.0"),
            )
        assert "already occupied" in str(exc_info.value)

    def test_tyre_lifecycle_retreading_and_cost_per_km(self):
        company = CompanyFactory()
        branch = BranchFactory(company=company)
        vehicle = VehicleFactory(company=company, home_branch=branch, current_odometer_km=Decimal("10000.0"))
        vendor = VendorFactory(company=company, vendor_type="workshop")

        tyre = Tyre.objects.create(
            company=company,
            serial_no="TYRE-LIFECYCLE",
            brand="Goodyear",
            size="295/80R22.5",
            status=TyreStatus.IN_STOCK,
            purchase_cost=Decimal("1000.00"),
        )

        # Fit tyre at 10,000 km
        fit_tyre(
            tyre_id=tyre.id,
            vehicle_id=vehicle.id,
            position="FR",
            installed_at=timezone.now().date() - datetime.timedelta(days=100),
            installed_km=Decimal("10000.0"),
        )

        # Remove tyre at 15,000 km for retreading -> 5000 km run
        remove_tyre(
            tyre_id=tyre.id,
            removed_at=timezone.now().date() - datetime.timedelta(days=10),
            removed_km=Decimal("15000.0"),
            tread_mm=Decimal("3.0"),
            reason="Worn tread",
            next_status=TyreStatus.RETREADING,
            vendor_id=vendor.id,
        )
        tyre.refresh_from_db()
        assert tyre.status == TyreStatus.RETREADING

        retread = TyreRetread.objects.get(tyre=tyre, status=TyreRetreadStatus.SENT)

        # Receive retread (accepted) at cost 500
        receive_retread(
            retread_id=retread.id,
            returned_at=timezone.now().date(),
            cost=Decimal("500.00"),
            accepted=True,
        )
        tyre.refresh_from_db()
        assert tyre.status == TyreStatus.IN_STOCK
        assert tyre.retread_count == 1

        # Cost per km: total cost = 1000 + 500 = 1500, km = 5000 -> 1500/5000 = 0.3000
        cost_km = get_tyre_cost_per_km(tyre.id)
        assert cost_km == Decimal("0.3000")

    def test_receive_retread_rejected_scraps_tyre(self):
        """receive_retread with accepted=False sets retread to rejected and tyre to scrapped"""
        company = CompanyFactory()
        branch = BranchFactory(company=company)
        vehicle = VehicleFactory(company=company, home_branch=branch, current_odometer_km=Decimal("10000.0"))
        vendor = VendorFactory(company=company, vendor_type="workshop")

        tyre = Tyre.objects.create(
            company=company,
            serial_no="TYRE-REJECT-RETREAD",
            brand="Michelin",
            size="295/80R22.5",
            status=TyreStatus.IN_STOCK,
            purchase_cost=Decimal("1200.00"),
        )
        fit_tyre(
            tyre_id=tyre.id,
            vehicle_id=vehicle.id,
            position="A1-L",
            installed_at=timezone.now().date() - datetime.timedelta(days=100),
            installed_km=Decimal("10000.0"),
        )
        remove_tyre(
            tyre_id=tyre.id,
            removed_at=timezone.now().date() - datetime.timedelta(days=10),
            removed_km=Decimal("15000.0"),
            tread_mm=Decimal("3.0"),
            reason="Worn tread for retread",
            next_status=TyreStatus.RETREADING,
            vendor_id=vendor.id,
        )
        retread = TyreRetread.objects.get(tyre=tyre, status=TyreRetreadStatus.SENT)

        returned_date = timezone.now().date()
        receive_retread(
            retread_id=retread.id,
            returned_at=returned_date,
            cost=Decimal("250.00"),
            accepted=False,
        )

        retread.refresh_from_db()
        assert retread.status == TyreRetreadStatus.REJECTED

        tyre.refresh_from_db()
        assert tyre.status == TyreStatus.SCRAPPED
        assert tyre.disposed_at == returned_date
        assert tyre.disposal_value == Decimal("0.00")


@pytest.mark.django_db
class TestMaintenanceJobLifecycle:
    def test_pm_job_request_start_labour_part_complete(self):
        """PM job request -> start -> labour + part issue -> complete (costs summed, vehicle available, schedule moved)"""
        company = CompanyFactory()
        branch = BranchFactory(company=company)
        setup_test_sequences(company, branch)

        category = ServiceCategory.objects.create(code="PM-50K", name="50,000 km Service")
        workshop = Workshop.objects.create(
            company=company,
            branch=branch,
            code="WS-MAIN",
            name="Main Workshop",
            workshop_type=WorkshopType.IN_HOUSE,
            labour_rate_per_hour=Decimal("150.00"),
        )
        vehicle = VehicleFactory(
            company=company,
            home_branch=branch,
            current_status="available",
            current_odometer_km=Decimal("49500.0"),
        )
        plan = MaintenancePlan.objects.create(
            company=company,
            name="PM 50K Plan",
            service_category=category,
            interval_km=Decimal("10000.0"),
            interval_days=90,
        )
        schedule = MaintenanceSchedule.objects.create(
            maintenance_plan=plan,
            vehicle=vehicle,
            next_due_date=timezone.now().date() + datetime.timedelta(days=5),
            next_due_km=Decimal("50000.0"),
            status=ScheduleStatus.DUE,
        )

        # 1. Request Maintenance (Auto-approved as no approval rule exists)
        job = request_maintenance(
            vehicle_id=vehicle.id,
            workshop_id=workshop.id,
            maintenance_type=MaintenanceType.PREVENTIVE,
            problem="Scheduled 50k service",
            service_category_id=category.id,
            schedule_id=schedule.id,
        )
        assert job.status == MaintenanceJobStatus.APPROVED

        # 2. Start Maintenance -> vehicle becomes 'in_workshop'
        job = start_maintenance(job.id, odometer_km=Decimal("50100.0"))
        assert job.status == MaintenanceJobStatus.IN_PROGRESS
        vehicle.refresh_from_db()
        assert vehicle.current_status == "in_workshop"

        # 3. Add labour: 4 hours @ 150 -> 600
        labour = add_maintenance_labour(
            job_id=job.id,
            description="Oil & filter change",
            hours=Decimal("4.00"),
            rate=Decimal("150.00"),
        )
        assert labour.amount == Decimal("600.00")

        # 4. Issue parts to job: 2 filters @ 100 -> 200
        part_cat = PartCategory.objects.create(code="PC-ENG", name="Engine", category_group="spare_parts")
        part = Part.objects.create(company=company, part_no="FLT-50", name="Oil Filter", part_category=part_cat, unit_of_measure="pcs")
        store = StockLocation.objects.create(company=company, branch=branch, name="Parts Store")
        post_stock_movement(
            part_id=part.id,
            stock_location_id=store.id,
            movement_type=StockMovementType.RECEIPT,
            quantity=Decimal("10.000"),
            unit_cost=Decimal("100.0000"),
        )
        post_stock_movement(
            part_id=part.id,
            stock_location_id=store.id,
            movement_type=StockMovementType.ISSUE,
            quantity=Decimal("2.000"),
            maintenance_job_id=job.id,
        )

        job.refresh_from_db()
        assert job.labour_cost == Decimal("600.00")
        assert job.parts_cost == Decimal("200.00")
        assert job.total_cost == Decimal("800.00")

        # 5. Complete Maintenance
        job = complete_maintenance(
            job_id=job.id,
            work_performed="50k PM service completed successfully",
            odometer_km=Decimal("50150.0"),
        )
        assert job.status == MaintenanceJobStatus.COMPLETED

        # Vehicle status should be 'available', and odometer advanced to 50150
        vehicle.refresh_from_db()
        assert vehicle.current_status == "available"
        assert vehicle.current_odometer_km == Decimal("50150.0")

        # Schedule updated: next_due_km = 50150 + 10000 = 60150, next_due_date = now + 90 days, status = 'ok'
        schedule.refresh_from_db()
        assert schedule.status == ScheduleStatus.OK
        assert schedule.last_done_date == timezone.now().date()
        assert schedule.last_done_km == Decimal("50150.0")
        assert schedule.next_due_km == Decimal("60150.0")

    def test_outsourced_workshop_vendor_type_validation(self):
        """Outsourced workshop vendor check: vendor_type must be workshop"""
        company = CompanyFactory()
        branch = BranchFactory(company=company)
        supplier_vendor = VendorFactory(company=company, vendor_type="supplier")
        workshop_vendor = VendorFactory(company=company, vendor_type="workshop")

        # Outsourced workshop with supplier vendor must fail
        with pytest.raises(BusinessRuleViolation) as exc_info:
            create_workshop(
                company_id=company.id,
                code="WS-OUT-1",
                name="Outsourced 1",
                workshop_type=WorkshopType.OUTSOURCED,
                vendor_id=supplier_vendor.id,
            )
        assert "vendor_type 'workshop'" in str(exc_info.value)

        # Outsourced workshop with workshop vendor succeeds
        ws = create_workshop(
            company_id=company.id,
            code="WS-OUT-2",
            name="Outsourced 2",
            workshop_type=WorkshopType.OUTSOURCED,
            vendor_id=workshop_vendor.id,
        )
        assert ws.workshop_type == WorkshopType.OUTSOURCED

    @patch("apps.maintenance.services.schedule_service.notify_role")
    def test_schedule_refresh_sends_alert_only_on_change_idempotent(self, mock_notify):
        """Schedule refresh sends maintenance_due only on the status change; second run sends nothing"""
        company = CompanyFactory()
        branch = BranchFactory(company=company)
        vehicle = VehicleFactory(company=company, home_branch=branch, current_odometer_km=Decimal("9500.0"))

        category = ServiceCategory.objects.create(code="PM-ALERT", name="Alert Service")
        plan = MaintenancePlan.objects.create(
            company=company,
            name="10k Alert Plan",
            service_category=category,
            interval_km=Decimal("10000.0"),
            reminder_before_km=Decimal("1000.0"),
        )
        generate_maintenance_schedules(company.id)
        sched = MaintenanceSchedule.objects.get(maintenance_plan=plan, vehicle=vehicle)
        assert sched.status == ScheduleStatus.OK
        assert sched.next_due_km == Decimal("19500.0")

        # Vehicle odometer crosses reminder threshold: 19500 - 1000 = 18500
        vehicle.current_odometer_km = Decimal("18600.0")
        vehicle.save(update_fields=["current_odometer_km"])

        # Run 1: Status changes from OK to DUE -> 1 notification sent, returns 1
        count1 = refresh_maintenance_schedules(company.id)
        assert count1 == 1
        sched.refresh_from_db()
        assert sched.status == ScheduleStatus.DUE
        mock_notify.assert_called_once()
        assert mock_notify.call_args.kwargs["alert_type_code"] == "maintenance_due"

        # Run 2: Status is already DUE -> 0 notifications sent, returns 0
        mock_notify.reset_mock()
        count2 = refresh_maintenance_schedules(company.id)
        assert count2 == 0
        mock_notify.assert_not_called()


@pytest.mark.django_db
class TestAssetService:
    def test_depreciation_run_idempotency(self):
        """Depreciation run twice creates entries once"""
        company = CompanyFactory()
        vehicle = VehicleFactory(company=company)

        now = timezone.now().date()
        period = FinancialPeriod.objects.create(
            company=company,
            fiscal_year=2026,
            period_no=1,
            start_date=now - datetime.timedelta(days=30),
            end_date=now,
            status="open",
        )

        book = VehicleAssetBook.objects.create(
            vehicle=vehicle,
            acquisition_date=now - datetime.timedelta(days=60),
            acquisition_cost=Decimal("120000.00"),
            depreciation_method=DepreciationMethod.STRAIGHT_LINE,
            useful_life_months=60,
            residual_value=Decimal("12000.00"),
            status=VehicleAssetStatus.ACTIVE,
        )

        # Run 1: Should create 1 entry
        count1 = run_depreciation(company.id, period.id)
        assert count1 == 1
        assert DepreciationEntry.objects.filter(vehicle_asset_book=book, financial_period=period).count() == 1

        entry = DepreciationEntry.objects.get(vehicle_asset_book=book, financial_period=period)
        expected_monthly = round((Decimal("120000.00") - Decimal("12000.00")) / Decimal("60"), 2)
        assert entry.amount == expected_monthly

        # Run 2 for the same period: Must insert nothing new
        count2 = run_depreciation(company.id, period.id)
        assert count2 == 0
        assert DepreciationEntry.objects.filter(vehicle_asset_book=book, financial_period=period).count() == 1

    def test_vehicle_disposal_guards(self):
        """Vehicle with fitted tyres cannot be disposed"""
        company = CompanyFactory()
        branch = BranchFactory(company=company)
        vehicle = VehicleFactory(company=company, home_branch=branch)

        book = VehicleAssetBook.objects.create(
            vehicle=vehicle,
            acquisition_date=timezone.now().date(),
            acquisition_cost=Decimal("80000.00"),
            useful_life_months=48,
            residual_value=Decimal("8000.00"),
            status=VehicleAssetStatus.ACTIVE,
        )

        tyre = Tyre.objects.create(
            company=company,
            serial_no="TYRE-DISPOSE",
            brand="Hankook",
            size="295/80R22.5",
            status=TyreStatus.IN_STOCK,
        )
        fit_tyre(
            tyre_id=tyre.id,
            vehicle_id=vehicle.id,
            position="RL",
            installed_at=timezone.now().date(),
            installed_km=Decimal("1000.0"),
        )

        # Attempt to dispose vehicle with fitted tyres should fail
        with pytest.raises(BusinessRuleViolation) as exc_info:
            dispose_vehicle(
                asset_book_id=book.id,
                disposal_date=timezone.now().date(),
                disposal_value=Decimal("5000.00"),
                disposal_reason="End of lifecycle",
            )
        assert "Remove all tyres before disposing vehicle" in str(exc_info.value)


@pytest.mark.django_db
class TestApprovalHandlers:
    def test_approval_decision_handlers(self):
        company = CompanyFactory()
        branch = BranchFactory(company=company)
        setup_test_sequences(company, branch)
        vehicle = VehicleFactory(company=company, home_branch=branch)
        workshop = Workshop.objects.create(
            company=company,
            branch=branch,
            code="WS-APP",
            name="Approval WS",
            workshop_type=WorkshopType.IN_HOUSE,
        )

        # 1. Maintenance Job approval handler
        job = MaintenanceJob.objects.create(
            company=company,
            branch=branch,
            job_card_no="JC-001",
            vehicle=vehicle,
            workshop=workshop,
            maintenance_type=MaintenanceType.CORRECTIVE,
            problem="Brake issue",
            status=MaintenanceJobStatus.REQUESTED,
        )
        handle_maintenance_approval_decision(job, "approved", "admin")
        job.refresh_from_db()
        assert job.status == MaintenanceJobStatus.APPROVED

        handle_maintenance_approval_decision(job, "rejected", "admin")
        job.refresh_from_db()
        assert job.status == MaintenanceJobStatus.REJECTED

        # 2. Requisition approval handler
        loc = StockLocation.objects.create(company=company, branch=branch, name="Store A")
        req = Requisition.objects.create(
            company=company,
            branch=branch,
            requisition_no="REQ-APP-1",
            stock_location=loc,
            status=RequisitionStatus.SUBMITTED,
        )
        handle_requisition_approval_decision(req, "approved", "admin")
        req.refresh_from_db()
        assert req.status == RequisitionStatus.APPROVED

        handle_requisition_approval_decision(req, "rejected", "admin")
        req.refresh_from_db()
        assert req.status == RequisitionStatus.REJECTED

        # 3. Purchase request approval handler
        pr = PurchaseRequest.objects.create(
            company=company,
            branch=branch,
            pr_no="PR-APP-1",
            status=PurchaseRequestStatus.SUBMITTED,
        )
        handle_purchase_approval_decision(pr, "approved", "admin")
        pr.refresh_from_db()
        assert pr.status == PurchaseRequestStatus.APPROVED

        handle_purchase_approval_decision(pr, "rejected", "admin")
        pr.refresh_from_db()
        assert pr.status == PurchaseRequestStatus.REJECTED
