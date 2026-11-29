from decimal import Decimal
from datetime import timedelta
import pytest
import uuid
from django.utils import timezone
from rest_framework import status
from rest_framework.test import APIClient

from apps.masterdata.tests.factories import (
    BranchFactory,
    CompanyFactory,
    LocationFactory,
    VehicleFactory,
    VendorFactory,
)
from apps.platform.models import (
    FinancialPeriod,
    NumberSequence,
    Permission,
    Role,
    RolePermission,
    UserRoleAssignment,
)
from apps.platform.tests.factories import UserFactory
from apps.maintenance.models import (
    DepreciationEntry,
    DepreciationMethod,
    MaintenanceJob,
    MaintenanceJobStatus,
    MaintenancePlan,
    MaintenanceSchedule,
    MaintenanceType,
    Part,
    PartCategory,
    PlanStatus,
    PurchaseRequest,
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
    TyreStatus,
    VehicleAssetBook,
    VehicleAssetStatus,
    Workshop,
    WorkshopCapability,
    WorkshopType,
)
from apps.maintenance.services.schedule_service import generate_maintenance_schedules


def setup_maintenance_sequences(company, branch):
    sequences = [
        ("job_card", f"{branch.code}-JC"),
        ("requisition", f"{branch.code}-REQ"),
        ("purchase_request", f"{branch.code}-PR"),
        ("stock_movement", f"{branch.code}-SM"),
    ]
    for doc_type, prefix in sequences:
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


@pytest.fixture
def api_client():
    return APIClient()


@pytest.fixture
def auth_user():
    user = UserFactory()
    user.is_superuser = True
    return user


@pytest.fixture
def setup_data():
    company = CompanyFactory()
    branch = BranchFactory(company=company)
    setup_maintenance_sequences(company, branch)
    loc = LocationFactory(company=company, branch=branch)
    vehicle = VehicleFactory(company=company, home_branch=branch, current_odometer_km=Decimal("10000.0"))
    category = ServiceCategory.objects.create(code="PM-A", name="A Service")
    part_cat = PartCategory.objects.create(code="OIL", name="Engine Oil", category_group="consumables")
    part = Part.objects.create(
        company=company,
        part_no="OIL-15W40",
        name="Engine Oil 15W40",
        part_category=part_cat,
        unit_of_measure="L",
    )
    stock_loc = StockLocation.objects.create(
        company=company,
        branch=branch,
        name="Main Store",
    )
    workshop = Workshop.objects.create(
        company=company,
        branch=branch,
        code="WS01",
        name="Central Workshop",
        workshop_type=WorkshopType.IN_HOUSE,
        labour_rate_per_hour=Decimal("50.00"),
    )
    return {
        "company": company,
        "branch": branch,
        "location": loc,
        "vehicle": vehicle,
        "category": category,
        "part_cat": part_cat,
        "part": part,
        "stock_loc": stock_loc,
        "workshop": workshop,
    }


@pytest.mark.django_db
class TestMaintenancePermissionsAPI:
    def test_permission_enforcement(self, api_client, setup_data):
        user = UserFactory()
        company = setup_data["company"]
        branch = setup_data["branch"]

        role, _ = Role.objects.get_or_create(code="maintenance_viewer", defaults={"name": "Maintenance Viewer"})
        UserRoleAssignment.objects.create(
            user=user,
            role=role,
            company=company,
            branch=branch,
            valid_from=timezone.now().date(),
        )

        read_perm, _ = Permission.objects.get_or_create(
            code="maintenance:read", defaults={"module": "maintenance", "action": "read"}
        )
        RolePermission.objects.get_or_create(role=role, permission=read_perm)

        api_client.force_authenticate(user=user)

        # GET should succeed (200)
        res = api_client.get("/api/v1/maintenance/workshops/")
        assert res.status_code == status.HTTP_200_OK

        # POST without maintenance:write should fail (403)
        post_res = api_client.post(
            "/api/v1/maintenance/workshops/",
            {
                "company_id": str(company.id),
                "branch_id": str(branch.id),
                "code": "WS-FAIL",
                "name": "Unauthorized WS",
                "workshop_type": "in_house",
            },
            format="json",
        )
        assert post_res.status_code == status.HTTP_403_FORBIDDEN

    def test_inventory_adjust_permission_enforcement(self, api_client, setup_data):
        user = UserFactory()
        company = setup_data["company"]
        branch = setup_data["branch"]
        part = setup_data["part"]
        stock_loc = setup_data["stock_loc"]

        role, _ = Role.objects.get_or_create(code="store_staff", defaults={"name": "Store Staff"})
        UserRoleAssignment.objects.create(
            user=user,
            role=role,
            company=company,
            branch=branch,
            valid_from=timezone.now().date(),
        )
        inv_read, _ = Permission.objects.get_or_create(
            code="inventory:read", defaults={"module": "inventory", "action": "read"}
        )
        inv_write, _ = Permission.objects.get_or_create(
            code="inventory:write", defaults={"module": "inventory", "action": "write"}
        )
        RolePermission.objects.get_or_create(role=role, permission=inv_read)
        RolePermission.objects.get_or_create(role=role, permission=inv_write)

        api_client.force_authenticate(user=user)

        # Attempting adjustment stock movement without inventory:adjust must return 403
        adj_res = api_client.post(
            "/api/v1/maintenance/stock-movements/",
            {
                "part_id": str(part.id),
                "stock_location_id": str(stock_loc.id),
                "movement_type": "adjustment",
                "quantity": "5.000",
                "unit_cost": "15.0000",
            },
            format="json",
        )
        assert adj_res.status_code == status.HTTP_403_FORBIDDEN


@pytest.mark.django_db
class TestEndpointMethodRestrictions:
    def test_delete_endpoint_restrictions(self, api_client, auth_user, setup_data):
        api_client.force_authenticate(user=auth_user)
        workshop = setup_data["workshop"]
        part = setup_data["part"]

        # Workshops cannot be deleted
        res = api_client.delete(f"/api/v1/maintenance/workshops/{workshop.id}/")
        assert res.status_code == status.HTTP_405_METHOD_NOT_ALLOWED

        # Parts cannot be deleted
        res = api_client.delete(f"/api/v1/maintenance/parts/{part.id}/")
        assert res.status_code == status.HTTP_405_METHOD_NOT_ALLOWED

        # Workshop capability CAN be deleted
        category = setup_data["category"]
        cap = WorkshopCapability.objects.create(workshop=workshop, service_category=category)
        del_cap = api_client.delete(f"/api/v1/maintenance/workshop-capabilities/{cap.id}/")
        assert del_cap.status_code == status.HTTP_204_NO_CONTENT

    def test_service_owned_tables_block_direct_mutation(self, api_client, auth_user, setup_data):
        api_client.force_authenticate(user=auth_user)
        company = setup_data["company"]
        branch = setup_data["branch"]
        vehicle = setup_data["vehicle"]

        # 1. MaintenanceSchedule
        plan = MaintenancePlan.objects.create(
            company=company,
            name="Plan API",
            service_category=setup_data["category"],
            interval_days=90,
            status=PlanStatus.ACTIVE,
        )
        generate_maintenance_schedules(company.id)
        sched = MaintenanceSchedule.objects.filter(maintenance_plan=plan).first()

        res_patch = api_client.patch(
            f"/api/v1/maintenance/schedules/{sched.id}/",
            {"status": "completed"},
            format="json",
        )
        assert res_patch.status_code == status.HTTP_405_METHOD_NOT_ALLOWED

        # 2. StockBalance
        sb, _ = StockBalance.objects.get_or_create(
            part=setup_data["part"],
            stock_location=setup_data["stock_loc"],
            defaults={"quantity_on_hand": Decimal("10.000")},
        )
        res_bal = api_client.patch(
            f"/api/v1/maintenance/stock-balances/{sb.id}/",
            {"quantity_on_hand": Decimal("20.000")},
            format="json",
        )
        assert res_bal.status_code == status.HTTP_405_METHOD_NOT_ALLOWED

        # 3. StockMovement
        sm = StockMovement.objects.create(
            company=company,
            movement_no=f"{branch.code}-SM-0001",
            movement_type=StockMovementType.RECEIPT,
            part=setup_data["part"],
            stock_location=setup_data["stock_loc"],
            quantity=Decimal("5.000"),
            unit_cost=Decimal("15.0000"),
        )
        res_sm = api_client.patch(
            f"/api/v1/maintenance/stock-movements/{sm.id}/",
            {"quantity": Decimal("10.000")},
            format="json",
        )
        assert res_sm.status_code == status.HTTP_405_METHOD_NOT_ALLOWED

        # 4. TyreFitment
        tyre = Tyre.objects.create(
            company=company,
            serial_no="TYRE-API-01",
            brand="Michelin",
            size="295/80R22.5",
            purchase_cost=Decimal("1200.00"),
            status=TyreStatus.IN_STOCK,
        )
        fitment = TyreFitment.objects.create(
            tyre=tyre,
            vehicle=vehicle,
            installed_at=timezone.now().date(),
            position="A1-L",
            installed_km=Decimal("10000.0"),
        )
        res_tf = api_client.patch(
            f"/api/v1/maintenance/tyre-fitments/{fitment.id}/",
            {"installed_km": Decimal("12000.0")},
            format="json",
        )
        assert res_tf.status_code == status.HTTP_405_METHOD_NOT_ALLOWED

        # 5. DepreciationEntry
        period = FinancialPeriod.objects.create(
            company=company,
            fiscal_year=2026,
            period_no=1,
            start_date=timezone.now().date() - timedelta(days=30),
            end_date=timezone.now().date(),
            status="open",
        )
        book = VehicleAssetBook.objects.create(
            vehicle=vehicle,
            acquisition_cost=Decimal("200000.00"),
            acquisition_date=timezone.now().date(),
            depreciation_method=DepreciationMethod.STRAIGHT_LINE,
            useful_life_months=60,
        )
        dep_entry = DepreciationEntry.objects.create(
            asset_type="vehicle",
            vehicle_asset_book=book,
            financial_period=period,
            amount=Decimal("3333.33"),
            accumulated_amount=Decimal("3333.33"),
            book_value=Decimal("196666.67"),
        )
        res_dep = api_client.patch(
            f"/api/v1/maintenance/depreciation-entries/{dep_entry.id}/",
            {"amount": Decimal("4000.00")},
            format="json",
        )
        assert res_dep.status_code == status.HTTP_405_METHOD_NOT_ALLOWED


@pytest.mark.django_db
class TestMaintenanceJobAPI:
    def test_job_lifecycle_via_api(self, api_client, auth_user, setup_data):
        api_client.force_authenticate(user=auth_user)
        company = setup_data["company"]
        branch = setup_data["branch"]
        vehicle = setup_data["vehicle"]
        category = setup_data["category"]
        workshop = setup_data["workshop"]

        # 1. Request Maintenance Job (POST)
        req_res = api_client.post(
            "/api/v1/maintenance/jobs/",
            {
                "vehicle_id": str(vehicle.id),
                "workshop_id": str(workshop.id),
                "service_category_id": str(category.id),
                "maintenance_type": "preventive",
                "problem": "Scheduled PM 10k service",
            },
            format="json",
        )
        assert req_res.status_code == status.HTTP_201_CREATED
        job_id = req_res.data["id"]
        assert req_res.data["job_card_no"].startswith(f"{branch.code}-JC")
        assert req_res.data["status"] == MaintenanceJobStatus.APPROVED

        # 2. Start Job
        start_res = api_client.post(
            f"/api/v1/maintenance/jobs/{job_id}/start/",
            {"odometer_km": 10500},
            format="json",
        )
        assert start_res.status_code == status.HTTP_200_OK
        assert start_res.data["status"] == MaintenanceJobStatus.IN_PROGRESS

        # 3. Add Labour
        labour_res = api_client.post(
            f"/api/v1/maintenance/jobs/{job_id}/add-labour/",
            {
                "description": "Oil and filter replacement",
                "hours": "3.50",
                "rate": "60.00",
            },
            format="json",
        )
        assert labour_res.status_code == status.HTTP_201_CREATED
        assert Decimal(str(labour_res.data["amount"])) == Decimal("210.00")

        # 4. Add External Service
        vendor = VendorFactory(company=company, vendor_type="workshop")
        ext_res = api_client.post(
            f"/api/v1/maintenance/jobs/{job_id}/add-external-service/",
            {
                "vendor_id": str(vendor.id),
                "description": "Wheel alignment",
                "amount": "150.00",
                "vendor_invoice_ref": "INV-WA-99",
            },
            format="json",
        )
        assert ext_res.status_code == status.HTTP_201_CREATED
        assert Decimal(str(ext_res.data["amount"])) == Decimal("150.00")

        # 5. Complete Job
        comp_res = api_client.post(
            f"/api/v1/maintenance/jobs/{job_id}/complete/",
            {
                "work_performed": "All PM checks passed successfully",
                "odometer_km": 10520,
            },
            format="json",
        )
        assert comp_res.status_code == status.HTTP_200_OK
        assert comp_res.data["status"] == MaintenanceJobStatus.COMPLETED
        assert Decimal(str(comp_res.data["total_cost"])) == Decimal("360.00")


@pytest.mark.django_db
class TestInventoryAPI:
    def test_stock_movement_and_requisition_flow(self, api_client, auth_user, setup_data):
        api_client.force_authenticate(user=auth_user)
        company = setup_data["company"]
        branch = setup_data["branch"]
        part = setup_data["part"]
        stock_loc = setup_data["stock_loc"]
        workshop = setup_data["workshop"]
        vehicle = setup_data["vehicle"]

        # 1. Post Receipt Stock Movement (Receive 20 units)
        sm_res = api_client.post(
            "/api/v1/maintenance/stock-movements/",
            {
                "part_id": str(part.id),
                "stock_location_id": str(stock_loc.id),
                "movement_type": "receipt",
                "quantity": "20.000",
                "unit_cost": "15.0000",
                "reason": "Initial inventory receipt",
            },
            format="json",
        )
        assert sm_res.status_code == status.HTTP_201_CREATED

        # Verify stock balance
        bal_res = api_client.get(f"/api/v1/maintenance/stock-balances/?part_id={part.id}")
        assert bal_res.status_code == status.HTTP_200_OK
        bal_data = bal_res.data.get("results", bal_res.data)
        assert Decimal(str(bal_data[0]["quantity_on_hand"])) == Decimal("20.000")

        # 2. Create Requisition and Line
        req = Requisition.objects.create(
            company=company,
            branch=branch,
            requisition_no=f"{branch.code}-REQ-0001",
            stock_location=stock_loc,
            status=RequisitionStatus.DRAFT,
        )
        req_line = RequisitionLine.objects.create(
            requisition=req,
            part=part,
            quantity_requested=Decimal("4.000"),
        )

        # 3. Submit Requisition
        sub_res = api_client.post(f"/api/v1/maintenance/requisitions/{req.id}/submit/")
        assert sub_res.status_code == status.HTTP_200_OK
        assert sub_res.data["status"] == RequisitionStatus.APPROVED

        # 4. Issue Requisition
        issue_res = api_client.post(
            f"/api/v1/maintenance/requisitions/{req.id}/issue/",
            {
                "lines": [
                    {
                        "requisition_line_id": str(req_line.id),
                        "quantity": "4.000",
                    }
                ],
            },
            format="json",
        )
        assert issue_res.status_code == status.HTTP_200_OK
        assert issue_res.data["status"] == RequisitionStatus.ISSUED

        # Balance should now be 16
        bal_after = api_client.get(f"/api/v1/maintenance/stock-balances/?part_id={part.id}")
        bal_after_data = bal_after.data.get("results", bal_after.data)
        assert Decimal(str(bal_after_data[0]["quantity_on_hand"])) == Decimal("16.000")


@pytest.mark.django_db
class TestTyresAPI:
    def test_tyre_lifecycle_via_api(self, api_client, auth_user, setup_data):
        api_client.force_authenticate(user=auth_user)
        company = setup_data["company"]
        vehicle = setup_data["vehicle"]

        # 1. Create Tyre
        tyre = Tyre.objects.create(
            company=company,
            serial_no="TYRE-API-FLOW",
            brand="Bridgestone",
            size="315/80R22.5",
            purchase_cost=Decimal("1400.00"),
            status=TyreStatus.IN_STOCK,
        )

        # 2. Fit Tyre
        fit_res = api_client.post(
            f"/api/v1/maintenance/tyres/{tyre.id}/fit/",
            {
                "tyre_id": str(tyre.id),
                "vehicle_id": str(vehicle.id),
                "position": "A1-L",
                "installed_at": timezone.now().date().isoformat(),
                "installed_km": "10000.0",
                "tread_mm": "18.00",
            },
            format="json",
        )
        assert fit_res.status_code == status.HTTP_200_OK

        tyre.refresh_from_db()
        assert tyre.status == TyreStatus.FITTED

        # 3. Remove Tyre
        vendor = VendorFactory(company=company, vendor_type="workshop")
        rem_res = api_client.post(
            f"/api/v1/maintenance/tyres/{tyre.id}/remove/",
            {
                "removed_at": (timezone.now() + timedelta(days=60)).date().isoformat(),
                "removed_km": "25000.0",
                "tread_mm": "6.00",
                "reason": "Sent for retreading",
                "next_status": "retreading",
                "vendor_id": str(vendor.id),
            },
            format="json",
        )
        assert rem_res.status_code == status.HTTP_200_OK

        tyre.refresh_from_db()
        assert tyre.status == TyreStatus.RETREADING

        # 4. Scrap Tyre
        scrap_res = api_client.post(
            f"/api/v1/maintenance/tyres/{tyre.id}/scrap/",
            {
                "disposed_at": timezone.now().date().isoformat(),
                "disposal_value": "50.00",
            },
            format="json",
        )
        assert scrap_res.status_code == status.HTTP_200_OK
        assert scrap_res.data["status"] == TyreStatus.SCRAPPED


@pytest.mark.django_db
class TestVehicleAssetAPI:
    def test_asset_disposal_via_api(self, api_client, auth_user, setup_data):
        api_client.force_authenticate(user=auth_user)
        company = setup_data["company"]
        vehicle = setup_data["vehicle"]

        # 1. Create Vehicle Asset Book
        book = VehicleAssetBook.objects.create(
            vehicle=vehicle,
            acquisition_cost=Decimal("180000.00"),
            acquisition_date=timezone.now().date() - timedelta(days=365),
            depreciation_method=DepreciationMethod.STRAIGHT_LINE,
            useful_life_months=60,
            residual_value=Decimal("30000.00"),
        )

        # 2. Dispose Vehicle
        disp_res = api_client.post(
            f"/api/v1/maintenance/asset-books/{book.id}/dispose/",
            {
                "disposal_date": timezone.now().date().isoformat(),
                "disposal_value": "140000.00",
                "disposal_reason": "Sold to salvage buyer",
            },
            format="json",
        )
        assert disp_res.status_code == status.HTTP_200_OK
        assert disp_res.data["status"] == VehicleAssetStatus.DISPOSED
        assert Decimal(str(disp_res.data["disposal_value"])) == Decimal("140000.00")

    def test_list_depreciation_entries_filtered_by_asset_book(self, api_client, auth_user, setup_data):
        api_client.force_authenticate(user=auth_user)
        company = setup_data["company"]
        branch = setup_data["branch"]

        vehicle1 = setup_data["vehicle"]
        vehicle2 = VehicleFactory(company=company, home_branch=branch, unit_no="TRK-999")

        book1 = VehicleAssetBook.objects.create(
            vehicle=vehicle1,
            acquisition_cost=Decimal("200000.00"),
            acquisition_date=timezone.now().date() - timedelta(days=200),
            depreciation_method=DepreciationMethod.STRAIGHT_LINE,
            useful_life_months=60,
            residual_value=Decimal("20000.00"),
        )
        book2 = VehicleAssetBook.objects.create(
            vehicle=vehicle2,
            acquisition_cost=Decimal("300000.00"),
            acquisition_date=timezone.now().date() - timedelta(days=200),
            depreciation_method=DepreciationMethod.STRAIGHT_LINE,
            useful_life_months=60,
            residual_value=Decimal("30000.00"),
        )

        period = FinancialPeriod.objects.create(
            company=company,
            fiscal_year=2026,
            period_no=5,
            start_date=timezone.now().date() - timedelta(days=60),
            end_date=timezone.now().date() - timedelta(days=30),
            status="open",
        )

        entry1 = DepreciationEntry.objects.create(
            asset_type="vehicle",
            vehicle_asset_book=book1,
            financial_period=period,
            amount=Decimal("3000.00"),
            accumulated_amount=Decimal("3000.00"),
            book_value=Decimal("197000.00"),
        )
        entry2 = DepreciationEntry.objects.create(
            asset_type="vehicle",
            vehicle_asset_book=book2,
            financial_period=period,
            amount=Decimal("4500.00"),
            accumulated_amount=Decimal("4500.00"),
            book_value=Decimal("295500.00"),
        )

        # 1. Query filtered by asset_book=book1.id
        res1 = api_client.get(f"/api/v1/maintenance/depreciation-entries/?asset_book={book1.id}")
        assert res1.status_code == status.HTTP_200_OK
        results1 = res1.data.get("results", res1.data)
        assert len(results1) == 1
        assert str(results1[0]["id"]) == str(entry1.id)
        assert str(results1[0]["vehicle_asset_book"]) == str(book1.id)

        # 2. Query filtered by asset_book=book2.id
        res2 = api_client.get(f"/api/v1/maintenance/depreciation-entries/?asset_book={book2.id}")
        assert res2.status_code == status.HTTP_200_OK
        results2 = res2.data.get("results", res2.data)
        assert len(results2) == 1
        assert str(results2[0]["id"]) == str(entry2.id)
        assert str(results2[0]["vehicle_asset_book"]) == str(book2.id)

        # 3. Query filtered by vehicle_asset_book alias
        res3 = api_client.get(f"/api/v1/maintenance/depreciation-entries/?vehicle_asset_book={book1.id}")
        assert res3.status_code == status.HTTP_200_OK
        results3 = res3.data.get("results", res3.data)
        assert len(results3) == 1
        assert str(results3[0]["id"]) == str(entry1.id)

