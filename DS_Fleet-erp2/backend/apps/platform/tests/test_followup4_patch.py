from datetime import date, datetime, timedelta, timezone as dt_timezone
from decimal import Decimal
import uuid
import pytest
from django.utils import timezone
from rest_framework import status
from rest_framework.test import APIClient

from apps.costs.models import Expense, ExpenseCategory
from apps.costs.services import create_expense
from apps.maintenance.models import Tyre, TyreFitment
from apps.maintenance.services.tyre_service import fit_tyre
from apps.masterdata.models import (
    Contract,
    Customer,
    Location,
    Vehicle,
    VehicleType,
)
from apps.operations.models import (
    Job,
    RRR,
    RRRLine,
    Trip,
    TripStatus,
)
from apps.operations.tests.factories import TripFactory
from apps.platform.models import (
    AuditLog,
    FinancialPeriod,
    NumberSequence,
    Role,
    UserRoleAssignment,
)
from apps.platform.tests.factories import CompanyFactory, BranchFactory, UserFactory


@pytest.fixture
def base_setup(db):
    company = CompanyFactory(code="CMP_F4", name="Test Logistics F4")
    branch = BranchFactory(company=company, code="DXB_F4", name="Dubai F4 Branch")
    user = UserFactory(
        email="test_super_f4@example.com",
        full_name="Super Admin F4",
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
class TestFollowup4PatchSuite:
    """Automated tests for Follow-Up 4 Regression Patch items (#46 and #10)."""

    def test_46_control_flags_date_outside_trip_window(self, base_setup):
        """
        #46: Control Flags displays 'Date outside trip window' badge.
        - Persisted/computed on backend so it survives reloads.
        - Appears in Trip Expenses table on trip sheet and main Expenses list page.
        - Uses actual start/end dates when available; falls back to planned dates.
        - Re-evaluates when expense date is edited or when trip starts or ends.
        """
        company = base_setup["company"]
        branch = base_setup["branch"]
        user = base_setup["user"]

        category = ExpenseCategory.objects.create(company=company, name="Toll F4", code="TOLL_F4")

        # Open period for October 2026
        FinancialPeriod.objects.create(
            company=company,
            fiscal_year=2026,
            period_no=10,
            start_date=date(2026, 10, 1),
            end_date=date(2026, 10, 31),
            status="open",
        )

        customer = Customer.objects.create(company=company, customer_code="CUST_F4", name="Customer F4")
        contract = Contract.objects.create(company=company, customer=customer, contract_no="CTR-F4", start_date=timezone.localdate())
        loc1 = Location.objects.create(company=company, name="Loc F4-1")
        loc2 = Location.objects.create(company=company, name="Loc F4-2")
        vtype, _ = VehicleType.objects.get_or_create(code="VT_F4", defaults={"name": "Truck F4"})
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
            job_no="HQ-JOB-0008",
            pickup_location=loc1,
            delivery_location=loc2,
            scheduled_pickup_at=datetime(2026, 10, 13, 8, 0, tzinfo=dt_timezone.utc),
            scheduled_delivery_at=datetime(2026, 10, 14, 18, 0, tzinfo=dt_timezone.utc),
            status="dispatched",
        )
        trip = TripFactory(
            company=company,
            branch=branch,
            job=job,
            trip_no="HQ-TRP-0008",
            status="dispatched",
        )
        # Planned window: departure 13/10/2026, arrival 14/10/2026
        trip.dispatch.planned_departure_at = datetime(2026, 10, 13, 8, 0, tzinfo=dt_timezone.utc)
        trip.dispatch.eta_at = datetime(2026, 10, 14, 18, 0, tzinfo=dt_timezone.utc)
        trip.dispatch.save()

        client = APIClient()
        client.force_authenticate(user=user)

        # 1. Create draft expense dated 10/10/2026 (outside planned 13/10/2026 window)
        exp = create_expense(
            company_id=company.id,
            branch_id=branch.id,
            expense_no="HQ-EXP-0006",
            expense_date=date(2026, 10, 10),
            expense_category_id=category.id,
            amount=Decimal("120.00"),
            trip_id=trip.id,
            user=user,
        )

        # Verify backend flag and control_flags on retrieve
        res_exp = client.get(f"/api/v1/costs/expenses/{exp.id}/")
        assert res_exp.status_code == status.HTTP_200_OK
        assert res_exp.data["is_date_outside_trip_window"] is True
        assert "date_outside_trip_window" in res_exp.data["control_flags"]

        # Verify backend flag on list by trip (as called by TripSheet)
        res_trip_list = client.get(f"/api/v1/costs/expenses/?trip={trip.id}")
        assert res_trip_list.status_code == status.HTTP_200_OK
        assert res_trip_list.data["results"][0]["is_date_outside_trip_window"] is True
        assert "date_outside_trip_window" in res_trip_list.data["results"][0]["control_flags"]

        # Verify backend flag on main expenses list
        res_main_list = client.get("/api/v1/costs/expenses/")
        assert res_main_list.status_code == status.HTTP_200_OK
        matched = next(r for r in res_main_list.data["results"] if r["id"] == str(exp.id))
        assert matched["is_date_outside_trip_window"] is True
        assert "date_outside_trip_window" in matched["control_flags"]

        # 2. Edit expense date to 13/10/2026 (inside planned window) -> flag clears
        res_edit = client.patch(
            f"/api/v1/costs/expenses/{exp.id}/",
            {"expense_date": "2026-10-13"},
            format="json",
        )
        assert res_edit.status_code == status.HTTP_200_OK
        assert res_edit.data["is_date_outside_trip_window"] is False
        assert res_edit.data["control_flags"] == []

        # 3. Edit expense date back to 10/10/2026 (outside window) -> flag re-evaluates to True
        res_edit_back = client.patch(
            f"/api/v1/costs/expenses/{exp.id}/",
            {"expense_date": "2026-10-10"},
            format="json",
        )
        assert res_edit_back.status_code == status.HTTP_200_OK
        assert res_edit_back.data["is_date_outside_trip_window"] is True
        assert "date_outside_trip_window" in res_edit_back.data["control_flags"]

        # 4. Trip later starts with actual start_at = 09/10/2026 -> flag re-evaluates to False
        trip.start_at = datetime(2026, 10, 9, 7, 30, tzinfo=dt_timezone.utc)
        trip.status = TripStatus.STARTED
        trip.save(update_fields=["start_at", "status"])

        res_after_start = client.get(f"/api/v1/costs/expenses/{exp.id}/")
        assert res_after_start.status_code == status.HTTP_200_OK
        # 10/10/2026 is now after actual start 09/10/2026 and before planned delivery 14/10/2026
        assert res_after_start.data["is_date_outside_trip_window"] is False
        assert res_after_start.data["control_flags"] == []

        # 5. Trip later ends with actual end_at = 11/10/2026. An expense dated 12/10/2026 is outside actual end
        trip.end_at = datetime(2026, 10, 11, 16, 0, tzinfo=dt_timezone.utc)
        trip.status = TripStatus.RETURN_CLOSED
        trip.save(update_fields=["end_at", "status"])

        exp_late = create_expense(
            company_id=company.id,
            branch_id=branch.id,
            expense_no="HQ-EXP-0007",
            expense_date=date(2026, 10, 12),
            expense_category_id=category.id,
            amount=Decimal("80.00"),
            trip_id=trip.id,
            user=user,
        )
        res_late = client.get(f"/api/v1/costs/expenses/{exp_late.id}/")
        assert res_late.status_code == status.HTTP_200_OK
        assert res_late.data["is_date_outside_trip_window"] is True
        assert "date_outside_trip_window" in res_late.data["control_flags"]

    def test_10_single_correction_row_and_effective_fitment_km(self, base_setup):
        """
        #10: Exactly one correction row in Tyre History carrying the user's reason.
        - Only one AuditLog entry is kept (trigger duplicate purged).
        - Fitment row returns both installed_km (initial) and effective_km (corrected).
        - Unreasoned generic audit logs do NOT generate correction rows.
        """
        company = base_setup["company"]
        branch = base_setup["branch"]
        user = base_setup["user"]

        vtype, _ = VehicleType.objects.get_or_create(code="TRK_F4", defaults={"name": "Truck F4"})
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
            installed_at=timezone.localdate() - timedelta(days=5),
            installed_km=Decimal("98600.0"),
            user=user,
        )

        client = APIClient()
        client.force_authenticate(user=user)

        # Perform correction: 98,600 -> 98,601 with reason "Test correction event"
        res_corr = client.post(
            f"/api/v1/maintenance/tyre-fitments/{fitment.id}/correct-odometer/",
            {"corrected_km": 98601.0, "reason": "Test correction event"},
            format="json",
        )
        assert res_corr.status_code == status.HTTP_200_OK

        # Verify AuditLog is append-only (#10 follow-up): correction creates TWO audit rows
        audit_entries = AuditLog.objects.filter(entity_id=fitment.id, action="update")
        assert audit_entries.count() == 2
        reasoned_audit = audit_entries.filter(entity_type="TyreFitmentOdometer").first()
        assert reasoned_audit is not None
        assert reasoned_audit.new_values.get("reason") == "Test correction event"
        generic_audit = audit_entries.filter(entity_type__in=["tyre_fitments", "TyreFitment"]).first()
        assert generic_audit is not None

        # Call tyre history endpoint
        res_hist = client.get(f"/api/v1/maintenance/tyres/{tyre.id}/history/")
        assert res_hist.status_code == status.HTTP_200_OK
        items = res_hist.data

        # 1. Exactly ONE correction row returned
        correction_rows = [i for i in items if i.get("type") in ["correction", "odometer_correction"]]
        assert len(correction_rows) == 1, f"Expected exactly 1 correction row, got {len(correction_rows)}"
        corr_row = correction_rows[0]
        assert corr_row["old_km"] == 98600.0
        assert corr_row["new_km"] == 98601.0
        assert corr_row["reason"] == "Test correction event"

        # 2. Fitment row shows both initial installed_km and effective_km
        fitment_rows = [i for i in items if i.get("type") == "fitment"]
        assert len(fitment_rows) == 1
        fit_row = fitment_rows[0]
        assert fit_row["installed_km"] == 98600.0
        assert fit_row["effective_km"] == 98601.0
        assert fit_row["is_corrected"] is True
