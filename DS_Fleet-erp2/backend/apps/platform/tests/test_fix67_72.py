import datetime
from decimal import Decimal
import uuid
import pytest
from rest_framework import status
from rest_framework.test import APIClient
from apps.platform.models import (
    ApprovalRule,
    ApprovalStep,
    Currency,
    Department,
    FinancialPeriod,
    Notification,
    Role,
    User,
    UserRoleAssignment,
)
from apps.platform.services.approval_service import act_on_approval, submit_for_approval
from apps.analytics.services.comparison_service import compare_entities
from apps.maintenance.models import (
    DepreciationEntry,
    VehicleAssetBook,
    VehicleAssetStatus,
    Workshop,
    Part,
)
from apps.masterdata.models import Customer, Driver, Vehicle, VehicleType
from apps.operations.models import Job, RRR, Trip
from apps.billing.models import Invoice
from apps.platform.tests.factories import (
    BranchFactory,
    CompanyFactory,
    RoleFactory,
    UserFactory,
)


@pytest.fixture
def base_setup(db):
    company = CompanyFactory()
    branch = BranchFactory(company=company)
    admin_user = UserFactory()
    super_role, _ = Role.objects.get_or_create(code="super_admin", defaults={"name": "Super Admin"})
    UserRoleAssignment.objects.create(
        user=admin_user,
        role=super_role,
        company=company,
        branch=branch,
        valid_from=datetime.date(2026, 1, 1),
    )
    currency, _ = Currency.objects.get_or_create(
        code="AED",
        defaults={"name": "UAE Dirham", "symbol": "AED", "decimals": 2},
    )
    return {
        "company": company,
        "branch": branch,
        "admin": admin_user,
        "currency": currency,
    }


# ==============================================================================
# FIX #67: Global Search tests
# ==============================================================================
@pytest.mark.django_db
class TestFix67GlobalSearch:
    def test_search_exact_record_number_returns_only_matching(self, base_setup):
        company = base_setup["company"]
        branch = base_setup["branch"]
        currency = base_setup["currency"]
        client = APIClient()
        client.force_authenticate(user=base_setup["admin"])

        cust = Customer.objects.create(company=company, name="Al Futtaim Logistics", customer_code="CUST-001")

        # Create two invoices
        inv1 = Invoice.objects.create(
            company=company,
            branch=branch,
            customer=cust,
            billing_basis="adhoc",
            invoice_no="HQ-INV-0004",
            invoice_date=datetime.date(2026, 10, 1),
            due_date=datetime.date(2026, 10, 31),
            currency=currency,
            total_amount=Decimal("1500.00"),
            status="draft",
        )
        inv2 = Invoice.objects.create(
            company=company,
            branch=branch,
            customer=cust,
            billing_basis="adhoc",
            invoice_no="HQ-INV-9999",
            invoice_date=datetime.date(2026, 10, 1),
            due_date=datetime.date(2026, 10, 31),
            currency=currency,
            total_amount=Decimal("2500.00"),
            status="draft",
        )

        # Search specifically for HQ-INV-0004
        res = client.get("/api/v1/billing/invoices/?search=HQ-INV-0004")
        assert res.status_code == status.HTTP_200_OK
        results = res.data.get("results", res.data)
        assert len(results) == 1
        assert results[0]["invoice_no"] == "HQ-INV-0004"

        # Search for non-existent invoice
        res_none = client.get("/api/v1/billing/invoices/?search=NON-EXISTENT")
        assert res_none.status_code == status.HTTP_200_OK
        results_none = res_none.data.get("results", res_none.data)
        assert len(results_none) == 0

    def test_search_unrelated_records_not_returned(self, base_setup):
        company = base_setup["company"]
        branch = base_setup["branch"]
        client = APIClient()
        client.force_authenticate(user=base_setup["admin"])

        vtype, _ = VehicleType.objects.get_or_create(code="TRUCK", defaults={"name": "Heavy Truck", "category": "heavy"})
        veh1 = Vehicle.objects.create(company=company, home_branch=branch, vehicle_type=vtype, unit_no="TRK-102", registration_no="DXB-102", current_status="available")
        veh2 = Vehicle.objects.create(company=company, home_branch=branch, vehicle_type=vtype, unit_no="TRK-999", registration_no="DXB-999", current_status="available")

        res = client.get("/api/v1/masterdata/vehicles/?search=TRK-102")
        assert res.status_code == status.HTTP_200_OK
        items = res.data.get("results", res.data)
        assert len(items) == 1
        assert items[0]["unit_no"] == "TRK-102"

    def test_user_without_invoice_permission_gets_no_invoice_results(self, base_setup):
        company = base_setup["company"]
        branch = base_setup["branch"]
        currency = base_setup["currency"]

        # User without billing:read or invoices:read
        driver_user = UserFactory()
        driver_role, _ = Role.objects.get_or_create(code="driver", defaults={"name": "Driver"})
        UserRoleAssignment.objects.create(user=driver_user, role=driver_role, company=company, branch=branch)

        cust = Customer.objects.create(company=company, name="Al Futtaim Logistics", customer_code="CUST-002")
        Invoice.objects.create(
            company=company,
            branch=branch,
            customer=cust,
            billing_basis="adhoc",
            invoice_no="HQ-INV-0004",
            invoice_date=datetime.date(2026, 10, 1),
            due_date=datetime.date(2026, 10, 31),
            currency=currency,
            total_amount=Decimal("1500.00"),
            status="draft",
        )

        client = APIClient()
        client.force_authenticate(user=driver_user)
        res = client.get("/api/v1/billing/invoices/?search=HQ-INV-0004")
        # DRF permission class raises 403 Forbidden for users without billing:read
        assert res.status_code == status.HTTP_403_FORBIDDEN


# ==============================================================================
# FIX #68: System Notifications for Approvals
# ==============================================================================
@pytest.mark.django_db
class TestFix68ApprovalNotifications:
    def test_approver_and_requester_notifications_flow(self, base_setup):
        company = base_setup["company"]
        branch = base_setup["branch"]

        # Maker: requester
        requester = UserFactory(full_name="Bilal Requester")
        driver_role, _ = Role.objects.get_or_create(code="driver", defaults={"name": "Driver"})
        UserRoleAssignment.objects.create(
            user=requester,
            role=driver_role,
            company=company,
            branch=branch,
            valid_from=datetime.date.today(),
        )

        # Checker: approver
        approver = UserFactory(full_name="Ali Approver")
        approver_role, _ = Role.objects.get_or_create(code="operations_manager", defaults={"name": "Operations Manager"})
        UserRoleAssignment.objects.create(
            user=approver,
            role=approver_role,
            company=company,
            branch=branch,
            valid_from=datetime.date.today(),
        )

        rule = ApprovalRule.objects.create(
            company=company,
            document_type="rrr",
            level=1,
            approver_role=approver_role,
            approver_type="role",
            approver_scope="same_branch",
            min_amount=Decimal("0.00"),
            max_amount=Decimal("10000.00"),
            status="active",
        )

        doc_id = uuid.uuid4()
        # 1. Submit for approval
        req = submit_for_approval(
            company_id=company.id,
            branch_id=branch.id,
            document_type="rrr",
            document_id=doc_id,
            amount=Decimal("5000.00"),
            requested_by=requester,
        )

        # Approver should receive 1 notification
        approver_notifs = Notification.objects.filter(user=approver, entity_id=doc_id)
        assert approver_notifs.count() == 1
        notif = approver_notifs.first()
        assert "Approval Required" in notif.title
        assert notif.entity_type == "rrr"
        assert notif.read_at is None

        # Requester should NOT be notified as approver
        requester_notifs = Notification.objects.filter(user=requester, entity_id=doc_id)
        assert requester_notifs.count() == 0

        # 2. Approver acts (approves)
        act_on_approval(
            request_id=req.id,
            action="approved",
            comment="Approved by Ali",
            actor=approver,
        )

        # Requester should now receive decision notification
        requester_decision_notifs = Notification.objects.filter(user=requester, entity_id=doc_id)
        assert requester_decision_notifs.count() == 1
        dec_notif = requester_decision_notifs.first()
        assert "Approved" in dec_notif.title
        assert dec_notif.read_at is None

        # 3. Mark read endpoint check
        client = APIClient()
        client.force_authenticate(user=approver)

        # Test POST /api/v1/platform/notifications/{id}/mark-read/
        res_alias = client.post(f"/api/v1/platform/notifications/{notif.id}/mark-read/")
        assert res_alias.status_code == status.HTTP_200_OK
        notif.refresh_from_db()
        assert notif.read_at is not None

        # Test POST /api/v1/platform/notifications/{id}/read/
        res_read = client.post(f"/api/v1/platform/notifications/{notif.id}/read/")
        assert res_read.status_code == status.HTTP_200_OK

    def test_department_approver_resolution(self, base_setup):
        company = base_setup["company"]
        branch = base_setup["branch"]

        dept = Department.objects.create(company=company, name="Finance Dept", code="FIN")
        approver_in_dept = UserFactory(department=dept)
        requester = UserFactory(department=dept)

        staff_role, _ = Role.objects.get_or_create(code="staff", defaults={"name": "Staff"})
        UserRoleAssignment.objects.create(user=approver_in_dept, role=staff_role, company=company, branch=branch)
        UserRoleAssignment.objects.create(user=requester, role=staff_role, company=company, branch=branch)

        ApprovalRule.objects.create(
            company=company,
            document_type="expense",
            level=1,
            approver_department=dept,
            approver_type="department",
            min_amount=Decimal("0.00"),
            status="active",
        )

        doc_id = uuid.uuid4()
        submit_for_approval(
            company_id=company.id,
            branch_id=branch.id,
            document_type="expense",
            document_id=doc_id,
            amount=Decimal("1200.00"),
            requested_by=requester,
        )

        assert Notification.objects.filter(user=approver_in_dept, entity_id=doc_id).count() == 1
        assert Notification.objects.filter(user=requester, entity_id=doc_id).count() == 0


# ==============================================================================
# FIX #69: Fixed Asset Management
# ==============================================================================
@pytest.mark.django_db
class TestFix69FixedAssets:
    def test_asset_book_creation_and_disposal_endpoints(self, base_setup):
        company = base_setup["company"]
        branch = base_setup["branch"]
        client = APIClient()
        client.force_authenticate(user=base_setup["admin"])

        vtype, _ = VehicleType.objects.get_or_create(
            code="TRUCK",
            defaults={"name": "Heavy Truck", "category": "heavy"},
        )
        vehicle = Vehicle.objects.create(
            company=company,
            home_branch=branch,
            vehicle_type=vtype,
            unit_no="TRK-901",
            registration_no="DXB-9010",
            current_status="available",
        )

        # 1. Register asset book via POST /api/v1/maintenance/asset-books/
        res = client.post(
            "/api/v1/maintenance/asset-books/",
            {
                "vehicle": str(vehicle.id),
                "acquisition_date": "2026-01-01",
                "acquisition_cost": "300000.00",
                "useful_life_months": 60,
                "residual_value": "30000.00",
                "depreciation_method": "straight_line",
            },
            format="json",
        )
        assert res.status_code == status.HTTP_201_CREATED
        book_id = res.data["id"]

        # Verify filtering by ?vehicle=
        list_res = client.get(f"/api/v1/maintenance/asset-books/?vehicle={vehicle.id}")
        assert list_res.status_code == status.HTTP_200_OK
        assert len(list_res.data["results"]) == 1

        # 2. Run depreciation via POST /api/v1/maintenance/asset-books/run-depreciation/
        period = FinancialPeriod.objects.create(
            company=company,
            fiscal_year=2026,
            period_no=1,
            start_date=datetime.date(2026, 1, 1),
            end_date=datetime.date(2026, 1, 31),
            status="open",
        )
        deprec_res = client.post(
            "/api/v1/maintenance/asset-books/run-depreciation/",
            {
                "company_id": str(company.id),
                "financial_period_id": str(period.id),
            },
            format="json",
        )
        assert deprec_res.status_code == status.HTTP_200_OK
        assert deprec_res.data["depreciation_entries_created"] == 1

        # 3. Dispose vehicle asset via POST /api/v1/maintenance/asset-books/{id}/dispose/
        disp_res = client.post(
            f"/api/v1/maintenance/asset-books/{book_id}/dispose/",
            {
                "disposal_date": "2026-10-15",
                "disposal_value": "180000.00",
                "disposal_reason": "Sold to third-party logistics provider",
            },
            format="json",
        )
        assert disp_res.status_code == status.HTTP_200_OK
        assert disp_res.data["status"] == "disposed"

        vehicle.refresh_from_db()
        assert vehicle.current_status == "disposed"


# ==============================================================================
# FIX #72 & Minor: Ranking ties and trailer filtering
# ==============================================================================
@pytest.mark.django_db
class TestFix72RankingsAndTies:
    def test_standard_competition_rank_1_2_2_4(self, base_setup):
        company = base_setup["company"]
        branch = base_setup["branch"]

        period = FinancialPeriod.objects.create(
            company=company,
            fiscal_year=2026,
            period_no=10,
            start_date=datetime.date(2026, 10, 1),
            end_date=datetime.date(2026, 10, 31),
            status="open",
        )

        vtype_truck, _ = VehicleType.objects.get_or_create(code="TRUCK", defaults={"name": "Heavy Truck", "category": "heavy"})
        vtype_trailer, _ = VehicleType.objects.get_or_create(code="TRAILER", defaults={"name": "Flatbed Trailer", "category": "trailer"})

        v1 = Vehicle.objects.create(company=company, home_branch=branch, vehicle_type=vtype_truck, unit_no="TRK-01", registration_no="DXB-01", current_status="available")
        v2 = Vehicle.objects.create(company=company, home_branch=branch, vehicle_type=vtype_truck, unit_no="TRK-02", registration_no="DXB-02", current_status="available")
        v3 = Vehicle.objects.create(company=company, home_branch=branch, vehicle_type=vtype_truck, unit_no="TRK-03", registration_no="DXB-03", current_status="available")
        v4 = Vehicle.objects.create(company=company, home_branch=branch, vehicle_type=vtype_truck, unit_no="TRK-04", registration_no="DXB-04", current_status="available")
        v_trailer = Vehicle.objects.create(company=company, home_branch=branch, vehicle_type=vtype_trailer, unit_no="TRL-01", registration_no="DXB-TRL", current_status="available")

        from apps.analytics.models import VehiclePeriodMetrics
        # v1 ($1000 profit), v2 ($500 profit), v3 ($500 profit - tie), v4 ($100 profit)
        for v, profit in [(v1, "1000.00"), (v2, "500.00"), (v3, "500.00"), (v4, "100.00")]:
            VehiclePeriodMetrics.objects.create(
                company=company,
                financial_period=period,
                vehicle=v,
                km_driven=Decimal("100.0"),
                trip_count=5,
                trip_revenue=Decimal(profit) + Decimal("200.00"),
                fuel_cost=Decimal("200.00"),
            )
        # v_trailer: 0 activity trailer (should be filtered from rankings)
        VehiclePeriodMetrics.objects.create(
            company=company,
            financial_period=period,
            vehicle=v_trailer,
            km_driven=Decimal("0.0"),
            trip_count=0,
            trip_revenue=Decimal("0.00"),
            fuel_cost=Decimal("0.00"),
        )

        results = compare_entities(company, period, "vehicle", "profit")
        ranks = [r["rank"] for r in results]
        # Standard competition rank gives 1, 2, 2, 4 (not dense rank 1, 2, 2, 3)
        assert ranks == [1, 2, 2, 4]
        # Zero-activity trailer is excluded
        assert not any(r["entity_name"].startswith("TRL-01") for r in results)
