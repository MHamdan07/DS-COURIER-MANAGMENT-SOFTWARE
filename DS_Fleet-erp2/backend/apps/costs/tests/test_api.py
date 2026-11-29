from decimal import Decimal
from datetime import timedelta
import pytest
from django.utils import timezone
from rest_framework import status
from rest_framework.test import APIClient
from apps.platform.models import FinancialPeriod, NumberSequence, Permission, Role, RolePermission, UserRoleAssignment
from apps.platform.tests.factories import BranchFactory, CompanyFactory, UserFactory
from apps.masterdata.models import Driver, Vehicle
from apps.masterdata.tests.factories import DriverFactory, VehicleFactory
from apps.costs.models import (
    AdvanceStatus,
    AllocationBasis,
    AllocationSourceType,
    DriverAdvance,
    Expense,
    ExpenseCategory,
    ExpenseStatus,
    FuelStatus,
    FuelTransaction,
    Incentive,
    IncentiveStatus,
)


@pytest.fixture
def api_setup():
    company = CompanyFactory()
    branch = BranchFactory(company=company)

    # All 8 permissions
    perm_codes = [
        ("fuel:read", "fuel", "read"),
        ("fuel:write", "fuel", "write"),
        ("expenses:read", "expenses", "read"),
        ("expenses:write", "expenses", "write"),
        ("expenses:reconcile", "expenses", "reconcile"),
        ("advances:write", "advances", "write"),
        ("incentives:write", "incentives", "write"),
        ("costs:allocate", "costs", "allocate"),
    ]
    perms = {}
    for code, mod, act in perm_codes:
        p, _ = Permission.objects.get_or_create(code=code, defaults={"module": mod, "action": act})
        perms[code] = p

    # Role definitions per SOW matrix
    role_specs = {
        "super_admin": list(perms.keys()),
        "finance_manager": list(perms.keys()),
        "finance_officer": ["fuel:read", "fuel:write", "expenses:read", "expenses:write", "expenses:reconcile", "advances:write"],
        "dispatcher": ["fuel:read", "fuel:write", "expenses:read", "expenses:write"],
        "ops_manager": ["fuel:read", "expenses:read", "expenses:write", "incentives:write"],
        "fleet_manager": ["fuel:read", "expenses:read"],
        "workshop_manager": ["expenses:read"],
        "management": ["fuel:read", "expenses:read"],
        "auditor": ["fuel:read", "expenses:read"],
    }

    users_by_role = {}
    today = timezone.now().date()

    for role_code, assigned_perms in role_specs.items():
        role, _ = Role.objects.get_or_create(code=role_code, defaults={"name": role_code.replace("_", " ").title()})
        for pcode in assigned_perms:
            RolePermission.objects.get_or_create(role=role, permission=perms[pcode])

        u = UserFactory()
        UserRoleAssignment.objects.create(
            user=u,
            role=role,
            company=company,
            branch=branch,
            valid_from=today - timedelta(days=1),
        )
        users_by_role[role_code] = u

    # Setup number sequences
    for doc in ["fuel", "expense", "advance"]:
        NumberSequence.objects.get_or_create(
            company=company,
            branch=branch,
            document_type=doc,
            fiscal_year=today.year,
            defaults={"prefix": f"{branch.code}-{doc.upper()}", "next_number": 1, "padding": 4, "reset_policy": "yearly"},
        )

    # Open financial period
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

    vehicle = VehicleFactory(company=company, home_branch=branch)
    driver = DriverFactory(company=company, home_branch=branch)
    category = ExpenseCategory.objects.create(company=company, code="GEN", name="General", requires_receipt=False)

    return {
        "company": company,
        "branch": branch,
        "users": users_by_role,
        "period": period,
        "vehicle": vehicle,
        "driver": driver,
        "category": category,
    }


@pytest.mark.django_db
class TestCostsApiPermissions:
    def test_fuel_endpoints_permissions(self, api_setup):
        company = api_setup["company"]
        branch = api_setup["branch"]
        vehicle = api_setup["vehicle"]
        users = api_setup["users"]

        fuel = FuelTransaction.objects.create(
            company=company,
            branch=branch,
            fuel_no="FL-API-1",
            transacted_at=timezone.now(),
            vehicle=vehicle,
            litres=Decimal("50.0"),
            rate_per_litre=Decimal("3.5"),
            fuel_type="diesel",
            status=FuelStatus.DRAFT,
        )

        client = APIClient()

        # 1. management has fuel:read -> can GET, cannot POST/PUT
        client.force_authenticate(user=users["management"])
        res = client.get(f"/api/v1/costs/fuel/{fuel.id}/")
        assert res.status_code == status.HTTP_200_OK

        payload = {
            "company": str(company.id),
            "branch": str(branch.id),
            "transacted_at": timezone.now().isoformat(),
            "vehicle": str(vehicle.id),
            "litres": "40.0",
            "rate_per_litre": "3.5",
            "fuel_type": "diesel",
        }
        res_create = client.post("/api/v1/costs/fuel/", payload, format="json")
        assert res_create.status_code == status.HTTP_403_FORBIDDEN

        # 2. dispatcher has fuel:write -> can POST
        client.force_authenticate(user=users["dispatcher"])
        res_create = client.post("/api/v1/costs/fuel/", payload, format="json")
        assert res_create.status_code == status.HTTP_201_CREATED

        # 3. workshop_manager has NO fuel:read or fuel:write -> 403 on both
        client.force_authenticate(user=users["workshop_manager"])
        res_read = client.get(f"/api/v1/costs/fuel/{fuel.id}/")
        assert res_read.status_code == status.HTTP_403_FORBIDDEN

    def test_expense_and_reconcile_permissions(self, api_setup):
        company = api_setup["company"]
        branch = api_setup["branch"]
        category = api_setup["category"]
        users = api_setup["users"]

        exp = Expense.objects.create(
            company=company,
            branch=branch,
            expense_no="EXP-API-1",
            expense_date=timezone.now().date(),
            expense_category=category,
            amount=Decimal("150.00"),
            status=ExpenseStatus.APPROVED,
        )

        client = APIClient()

        # 1. dispatcher has expenses:read and expenses:write, but NOT expenses:reconcile
        client.force_authenticate(user=users["dispatcher"])
        res_rec = client.post(f"/api/v1/costs/expenses/{exp.id}/reconcile/")
        assert res_rec.status_code == status.HTTP_403_FORBIDDEN

        # 2. finance_officer HAS expenses:reconcile -> succeeds
        client.force_authenticate(user=users["finance_officer"])
        res_rec_ok = client.post(f"/api/v1/costs/expenses/{exp.id}/reconcile/")
        assert res_rec_ok.status_code == status.HTTP_200_OK
        exp.refresh_from_db()
        assert exp.status == ExpenseStatus.RECONCILED

    def test_advance_and_incentive_permissions(self, api_setup):
        company = api_setup["company"]
        branch = api_setup["branch"]
        driver = api_setup["driver"]
        users = api_setup["users"]

        client = APIClient()

        # 1. Driver advance issuance requires advances:write
        # dispatcher does NOT have advances:write
        client.force_authenticate(user=users["dispatcher"])
        res_adv = client.post(
            "/api/v1/costs/advances/",
            {"company": str(company.id), "driver": str(driver.id), "amount": "500.00"},
            format="json",
        )
        assert res_adv.status_code == status.HTTP_403_FORBIDDEN

        # finance_officer HAS advances:write -> succeeds
        client.force_authenticate(user=users["finance_officer"])
        res_adv_ok = client.post(
            "/api/v1/costs/advances/",
            {"company": str(company.id), "driver": str(driver.id), "amount": "500.00"},
            format="json",
        )
        assert res_adv_ok.status_code == status.HTTP_201_CREATED

        # 2. Incentive issuance requires incentives:write
        # dispatcher does NOT have incentives:write
        client.force_authenticate(user=users["dispatcher"])
        res_inc = client.post(
            "/api/v1/costs/incentives/",
            {"company": str(company.id), "driver": str(driver.id), "amount": "300.00", "incentive_type": "bonus"},
            format="json",
        )
        assert res_inc.status_code == status.HTTP_403_FORBIDDEN

        # ops_manager HAS incentives:write -> succeeds
        client.force_authenticate(user=users["ops_manager"])
        res_inc_ok = client.post(
            "/api/v1/costs/incentives/",
            {"company": str(company.id), "driver": str(driver.id), "amount": "300.00", "incentive_type": "bonus"},
            format="json",
        )
        assert res_inc_ok.status_code == status.HTTP_201_CREATED

    def test_cost_allocation_permissions(self, api_setup):
        company = api_setup["company"]
        period = api_setup["period"]
        users = api_setup["users"]

        client = APIClient()

        # ops_manager does NOT have costs:allocate
        client.force_authenticate(user=users["ops_manager"])
        res_alloc = client.post(
            "/api/v1/costs/allocations/",
            {
                "company_id": str(company.id),
                "financial_period_id": str(period.id),
                "source_type": "overhead",
                "basis": "fixed",
                "amount": "1000.00",
            },
            format="json",
        )
        assert res_alloc.status_code == status.HTTP_403_FORBIDDEN

        # finance_manager HAS costs:allocate -> succeeds
        client.force_authenticate(user=users["finance_manager"])
        res_alloc_ok = client.post(
            "/api/v1/costs/allocations/",
            {
                "company_id": str(company.id),
                "financial_period_id": str(period.id),
                "source_type": "overhead",
                "basis": "fixed",
                "amount": "1000.00",
            },
            format="json",
        )
        assert res_alloc_ok.status_code == status.HTTP_201_CREATED
        assert "Successfully allocated" in res_alloc_ok.data["message"]
