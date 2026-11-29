from datetime import date, timedelta
from decimal import Decimal
import pytest
from django.utils import timezone
from rest_framework import status
from rest_framework.test import APIClient

from apps.platform.models import AuditLog, FinancialPeriod, NumberSequence, Permission, Role, RolePermission, UserRoleAssignment
from apps.platform.tests.factories import BranchFactory, CompanyFactory, UserFactory
from apps.masterdata.models import Location, VehicleType
from apps.masterdata.tests.factories import CustomerFactory, LocationFactory, VehicleFactory, VehicleTypeFactory
from apps.costs.models import (
    Expense,
    ExpenseCategory,
    ExpenseStatus,
    FuelStatus,
    FuelTransaction,
    PLBucket,
)
from apps.costs.services.fuel_service import delete_fuel_transaction, submit_fuel_transaction
from apps.operations.models import OperationException, RRR
from apps.billing.models import Invoice
from apps.analytics.services.refresh_service import refresh_vehicle_period_metrics
from apps.analytics.services.reporting_service import get_vehicle_pnl
from core.exceptions import BusinessRuleViolation


@pytest.fixture
def a2_setup():
    company = CompanyFactory()
    branch = BranchFactory(company=company)

    # Permissions
    perm_codes = [
        ("fuel:read", "fuel", "read"),
        ("fuel:write", "fuel", "write"),
        ("expenses:read", "expenses", "read"),
        ("expenses:write", "expenses", "write"),
        ("expenses:reconcile", "expenses", "reconcile"),
        ("billing:read", "billing", "read"),
        ("billing:write", "billing", "write"),
        ("rrr:read", "operations", "read"),
        ("rrr:write", "operations", "write"),
        ("analytics:read", "analytics", "read"),
    ]
    perms = []
    for code, mod, act in perm_codes:
        p, _ = Permission.objects.get_or_create(code=code, defaults={"module": mod, "action": act, "name": code})
        perms.append(p)

    role, _ = Role.objects.get_or_create(code="a2_admin", defaults={"name": "A2 Admin"})
    for p in perms:
        RolePermission.objects.get_or_create(role=role, permission=p)

    today = timezone.now().date()
    user = UserFactory()
    UserRoleAssignment.objects.create(
        user=user,
        role=role,
        company=company,
        branch=branch,
        valid_from=today - timedelta(days=1),
    )

    # Number sequences
    for entity in ["expense", "fuel", "invoice", "rrr", "trip", "job"]:
        NumberSequence.objects.get_or_create(
            company=company,
            branch=branch,
            document_type=entity,
            fiscal_year=today.year,
            defaults={"next_number": 1, "prefix": entity.upper()[:3], "padding": 4},
        )

    # Open financial period
    period = FinancialPeriod.objects.create(
        company=company,
        fiscal_year=today.year,
        period_no=today.month,
        start_date=today.replace(day=1),
        end_date=(today.replace(day=1) + timedelta(days=32)).replace(day=1) - timedelta(days=1),
        status="open",
    )

    vehicle = VehicleFactory(company=company, home_branch=branch)
    category = ExpenseCategory.objects.create(
        company=company,
        code="misc",
        name="Miscellaneous",
        pl_bucket=PLBucket.OTHER,
        status="active",
    )

    client = APIClient()
    client.force_authenticate(user=user)

    return {
        "company": company,
        "branch": branch,
        "user": user,
        "client": client,
        "vehicle": vehicle,
        "category": category,
        "period": period,
    }


@pytest.mark.django_db
class TestBatchA2:
    def test_a2_3_expense_idempotency(self, a2_setup):
        client = a2_setup["client"]
        company = a2_setup["company"]
        branch = a2_setup["branch"]
        category = a2_setup["category"]
        vehicle = a2_setup["vehicle"]

        payload = {
            "company": str(company.id),
            "branch": str(branch.id),
            "expense_date": str(timezone.now().date()),
            "expense_category": str(category.id),
            "vehicle": str(vehicle.id),
            "amount": "1500.00",
            "description": "Idempotency test expense",
        }

        # First request with Idempotency-Key
        res1 = client.post("/api/v1/costs/expenses/", payload, HTTP_IDEMPOTENCY_KEY="key-exp-001")
        assert res1.status_code == status.HTTP_201_CREATED
        exp1_id = res1.data["id"]

        # Second request with SAME Idempotency-Key
        res2 = client.post("/api/v1/costs/expenses/", payload, HTTP_IDEMPOTENCY_KEY="key-exp-001")
        assert res2.status_code in [status.HTTP_200_OK, status.HTTP_201_CREATED]
        assert res2.data["id"] == exp1_id

        # Exactly 1 record created
        assert Expense.objects.filter(description="Idempotency test expense").count() == 1

    def test_a2_3_fuel_idempotency(self, a2_setup):
        client = a2_setup["client"]
        company = a2_setup["company"]
        branch = a2_setup["branch"]
        vehicle = a2_setup["vehicle"]

        payload = {
            "company": str(company.id),
            "branch": str(branch.id),
            "vehicle": str(vehicle.id),
            "transacted_at": timezone.now().isoformat(),
            "litres": "120.00",
            "rate_per_litre": "285.50",
            "fuel_type": "diesel",
        }

        res1 = client.post("/api/v1/costs/fuel/", payload, HTTP_IDEMPOTENCY_KEY="key-fuel-001")
        assert res1.status_code == status.HTTP_201_CREATED
        fuel1_id = res1.data["id"]

        res2 = client.post("/api/v1/costs/fuel/", payload, HTTP_IDEMPOTENCY_KEY="key-fuel-001")
        assert res2.status_code in [status.HTTP_200_OK, status.HTTP_201_CREATED]
        assert res2.data["id"] == fuel1_id

        assert FuelTransaction.objects.filter(litres=Decimal("120.00")).count() == 1

    def test_a2_3_invoice_idempotency(self, a2_setup):
        client = a2_setup["client"]
        company = a2_setup["company"]
        branch = a2_setup["branch"]
        customer = CustomerFactory(company=company)

        payload = {
            "customer_id": str(customer.id),
            "branch_id": str(branch.id),
            "billing_basis": "trip",
        }

        res1 = client.post("/api/v1/billing/invoices/", payload, HTTP_IDEMPOTENCY_KEY="key-inv-001")
        assert res1.status_code == status.HTTP_201_CREATED
        inv1_id = res1.data["id"]

        res2 = client.post("/api/v1/billing/invoices/", payload, HTTP_IDEMPOTENCY_KEY="key-inv-001")
        assert res2.status_code in [status.HTTP_200_OK, status.HTTP_201_CREATED]
        assert res2.data["id"] == inv1_id

        assert Invoice.objects.filter(customer=customer).count() == 1

    def test_a2_3_rrr_idempotency(self, a2_setup):
        client = a2_setup["client"]
        company = a2_setup["company"]
        branch = a2_setup["branch"]
        customer = CustomerFactory(company=company)
        origin = LocationFactory(company=company)
        dest = LocationFactory(company=company)
        vtype = VehicleTypeFactory()

        payload = {
            "company_id": str(company.id),
            "branch_id": str(branch.id),
            "customer_id": str(customer.id),
            "pickup_location_id": str(origin.id),
            "destination_location_id": str(dest.id),
            "required_at": (timezone.now() + timedelta(days=1)).isoformat(),
            "lines": [
                {"vehicle_type_id": str(vtype.id), "quantity": 1, "driver_required": True}
            ],
        }

        res1 = client.post("/api/v1/operations/rrrs/", payload, format="json", HTTP_IDEMPOTENCY_KEY="key-rrr-001")
        assert res1.status_code == status.HTTP_201_CREATED
        rrr1_id = res1.data["id"]

        res2 = client.post("/api/v1/operations/rrrs/", payload, format="json", HTTP_IDEMPOTENCY_KEY="key-rrr-001")
        assert res2.status_code in [status.HTTP_200_OK, status.HTTP_201_CREATED]
        assert res2.data["id"] == rrr1_id

        assert RRR.objects.filter(customer=customer).count() == 1

    def test_a2_4_duplicate_fuel_warning_on_later_entry_only(self, a2_setup):
        company = a2_setup["company"]
        branch = a2_setup["branch"]
        vehicle = a2_setup["vehicle"]
        user = a2_setup["user"]
        now = timezone.now()

        # Create two fuel transactions for same vehicle, same litres within 5 minutes
        fuel_earlier = FuelTransaction.objects.create(
            company=company,
            branch=branch,
            fuel_no="HQ-FUEL-0001",
            vehicle=vehicle,
            transacted_at=now,
            litres=Decimal("100.00"),
            rate_per_litre=Decimal("280.00"),
            fuel_type="diesel",
            status=FuelStatus.DRAFT,
            created_by=user.id,
        )

        fuel_later = FuelTransaction.objects.create(
            company=company,
            branch=branch,
            fuel_no="HQ-FUEL-0002",
            vehicle=vehicle,
            transacted_at=now + timedelta(minutes=4),
            litres=Decimal("100.00"),
            rate_per_litre=Decimal("280.00"),
            fuel_type="diesel",
            status=FuelStatus.DRAFT,
            created_by=user.id,
        )

        # Draft save does not raise exceptions
        assert OperationException.objects.filter(source_entity_id__in=[fuel_earlier.id, fuel_later.id]).count() == 0

        # Submit earlier entry -> no duplicate exception
        submit_fuel_transaction(fuel_earlier.id, user=user)
        assert not OperationException.objects.filter(source_entity_id=fuel_earlier.id, exception_type="fuel_duplicate").exists()

        # Submit later entry -> duplicate exception created on the LATER entry only!
        submit_fuel_transaction(fuel_later.id, user=user)
        dup_exc = OperationException.objects.filter(source_entity_id=fuel_later.id, exception_type="fuel_duplicate").first()
        assert dup_exc is not None

        # Check serializer control_flags on later entry
        from apps.costs.api.serializers import FuelTransactionSerializer
        ser = FuelTransactionSerializer(fuel_later)
        flags = ser.data.get("control_flags", [])
        assert any("Possible duplicate of HQ-FUEL-0001" in f for f in flags)

        # Earlier entry should NOT have duplicate flag
        ser_earlier = FuelTransactionSerializer(fuel_earlier)
        assert not any("Possible duplicate" in f for f in ser_earlier.data.get("control_flags", []))

    def test_a2_5_draft_fuel_delete_and_audit_log(self, a2_setup):
        company = a2_setup["company"]
        branch = a2_setup["branch"]
        vehicle = a2_setup["vehicle"]
        user = a2_setup["user"]

        fuel = FuelTransaction.objects.create(
            company=company,
            branch=branch,
            fuel_no="HQ-FUEL-DEL-01",
            vehicle=vehicle,
            transacted_at=timezone.now(),
            litres=Decimal("50.00"),
            rate_per_litre=Decimal("280.00"),
            fuel_type="diesel",
            status=FuelStatus.DRAFT,
            created_by=user.id,
        )

        # Delete draft
        delete_fuel_transaction(fuel.id, user=user)
        assert not FuelTransaction.objects.filter(id=fuel.id).exists()

        # Audit log entry created
        audit = AuditLog.objects.filter(entity_type="fuel_transaction", entity_id=fuel.id, action="delete").first()
        assert audit is not None
        assert audit.old_values["fuel_no"] == "HQ-FUEL-DEL-01"

    def test_a2_5_non_draft_fuel_cannot_be_deleted(self, a2_setup):
        company = a2_setup["company"]
        branch = a2_setup["branch"]
        vehicle = a2_setup["vehicle"]
        user = a2_setup["user"]

        fuel = FuelTransaction.objects.create(
            company=company,
            branch=branch,
            fuel_no="HQ-FUEL-SUB-01",
            vehicle=vehicle,
            transacted_at=timezone.now(),
            litres=Decimal("50.00"),
            rate_per_litre=Decimal("280.00"),
            fuel_type="diesel",
            status=FuelStatus.SUBMITTED,
            created_by=user.id,
        )

        with pytest.raises(BusinessRuleViolation, match="cannot be deleted"):
            delete_fuel_transaction(fuel.id, user=user)

    def test_a2_6_tolls_expense_in_vehicle_pnl(self, a2_setup):
        company = a2_setup["company"]
        branch = a2_setup["branch"]
        vehicle = a2_setup["vehicle"]
        period = a2_setup["period"]
        user = a2_setup["user"]

        # Category with pl_bucket="tolls"
        tolls_cat = ExpenseCategory.objects.create(
            company=company,
            code="m2_toll",
            name="M-2 Motorway Tolls",
            pl_bucket=PLBucket.TOLLS,
            status="active",
        )

        # Approved expense for vehicle
        Expense.objects.create(
            company=company,
            branch=branch,
            expense_no="HQ-EXP-TOLL-01",
            expense_date=period.start_date + timedelta(days=2),
            expense_category=tolls_cat,
            vehicle=vehicle,
            amount=Decimal("4500.00"),
            status=ExpenseStatus.APPROVED,
            created_by=user.id,
        )

        refresh_vehicle_period_metrics(company, period, vehicle=vehicle)

        pnl = get_vehicle_pnl(company, period, vehicle=vehicle)
        assert len(pnl) == 1
        assert pnl[0]["toll_cost"] == Decimal("4500.00")

    def test_a2_cors_preflight_allows_idempotency_key(self, api_client):
        from django.conf import settings
        origin = settings.CORS_ALLOWED_ORIGINS[0] if settings.CORS_ALLOWED_ORIGINS else "http://localhost:5173"

        response = api_client.options(
            "/api/v1/costs/fuel/",
            HTTP_ORIGIN=origin,
            HTTP_ACCESS_CONTROL_REQUEST_METHOD="POST",
            HTTP_ACCESS_CONTROL_REQUEST_HEADERS="idempotency-key,authorization,content-type",
        )

        assert response.status_code == status.HTTP_200_OK
        allow_headers = response.headers.get("Access-Control-Allow-Headers", "")
        allow_headers_list = [h.strip().lower() for h in allow_headers.split(",")]
        assert "idempotency-key" in allow_headers_list

