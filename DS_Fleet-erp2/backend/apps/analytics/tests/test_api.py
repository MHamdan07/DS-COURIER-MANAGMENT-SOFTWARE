from decimal import Decimal
import pytest
from django.utils import timezone
from rest_framework import status
from rest_framework.test import APITestCase

from apps.platform.models import (
    Permission,
    Role,
    RolePermission,
    UserRoleAssignment,
)
from apps.platform.tests.factories import BranchFactory, CompanyFactory, CurrencyFactory, UserFactory
from apps.masterdata.tests.factories import VehicleFactory
from apps.analytics.models import (
    KPIDefinition,
    KPIUnit,
    Target,
    TargetScopeType,
    VehiclePeriodMetrics,
)
from apps.analytics.tests.factories import FinancialPeriodFactory, KPIDefinitionFactory


@pytest.mark.django_db
class TestAnalyticsAPI(APITestCase):
    @classmethod
    def setUpTestData(cls):
        cls.company = CompanyFactory()
        cls.currency = cls.company.base_currency or CurrencyFactory(code="AED")
        cls.branch = BranchFactory(company=cls.company)
        cls.period = FinancialPeriodFactory(company=cls.company, fiscal_year=2026, period_no=1)

        # Seed permissions
        cls.p_read, _ = Permission.objects.update_or_create(
            code="analytics:read", defaults={"module": "analytics", "action": "read"}
        )
        cls.p_exec, _ = Permission.objects.update_or_create(
            code="analytics:executive", defaults={"module": "analytics", "action": "executive"}
        )
        cls.p_conf, _ = Permission.objects.update_or_create(
            code="analytics:configure", defaults={"module": "analytics", "action": "configure"}
        )

        # Roles
        cls.role_super_admin, _ = Role.objects.get_or_create(code="super_admin", defaults={"name": "Super Admin"})
        cls.role_mgmt, _ = Role.objects.get_or_create(code="management", defaults={"name": "Management"})
        cls.role_fin_mgr, _ = Role.objects.get_or_create(code="finance_manager", defaults={"name": "Finance Manager"})
        cls.role_auditor, _ = Role.objects.get_or_create(code="auditor", defaults={"name": "Auditor"})

        # Role permissions
        for p in [cls.p_read, cls.p_exec, cls.p_conf]:
            RolePermission.objects.get_or_create(role=cls.role_mgmt, permission=p)

        for p in [cls.p_read, cls.p_conf]:
            RolePermission.objects.get_or_create(role=cls.role_fin_mgr, permission=p)

        RolePermission.objects.get_or_create(role=cls.role_auditor, permission=cls.p_read)

        # Users
        today = timezone.now().date()
        cls.user_mgmt = UserFactory()
        UserRoleAssignment.objects.create(user=cls.user_mgmt, role=cls.role_mgmt, company=cls.company, valid_from=today)

        cls.user_fin_mgr = UserFactory()
        UserRoleAssignment.objects.create(user=cls.user_fin_mgr, role=cls.role_fin_mgr, company=cls.company, valid_from=today)

        cls.user_auditor = UserFactory()
        UserRoleAssignment.objects.create(user=cls.user_auditor, role=cls.role_auditor, company=cls.company, valid_from=today)

        cls.user_unprivileged = UserFactory()

        # Seed sample KPI definition
        cls.kpi1, _ = KPIDefinition.objects.get_or_create(
            code="revenue",
            defaults={
                "name": "Revenue",
                "unit": KPIUnit.CURRENCY,
                "description": "Net Billed Revenue",
            },
        )

        cls.vehicle = VehicleFactory(company=cls.company, home_branch=cls.branch)
        cls.vpm = VehiclePeriodMetrics.objects.create(
            company=cls.company,
            vehicle=cls.vehicle,
            financial_period=cls.period,
            km_driven=Decimal("1200.0"),
            trip_revenue=Decimal("15000.00"),
            fuel_cost=Decimal("3000.00"),
        )

    # 1. KPI Definitions (analytics:read)
    def test_kpi_definitions_endpoint(self):
        url = "/api/v1/analytics/kpi-definitions/"
        # 401
        res = self.client.get(url)
        assert res.status_code == status.HTTP_401_UNAUTHORIZED

        # 403
        self.client.force_authenticate(user=self.user_unprivileged)
        res = self.client.get(url)
        assert res.status_code == status.HTTP_403_FORBIDDEN

        # 200 (auditor has analytics:read)
        self.client.force_authenticate(user=self.user_auditor)
        res = self.client.get(url)
        assert res.status_code == status.HTTP_200_OK
        assert len(res.data) >= 1

    # 2. Targets CRUD (read: analytics:read, write: analytics:configure)
    def test_targets_crud_permissions(self):
        url = "/api/v1/analytics/targets/"

        # Read with auditor (analytics:read) -> OK
        self.client.force_authenticate(user=self.user_auditor)
        res_list = self.client.get(url)
        assert res_list.status_code == status.HTTP_200_OK

        # Create with auditor (lacks analytics:configure) -> 403
        payload = {
            "company": str(self.company.id),
            "kpi_definition": str(self.kpi1.id),
            "scope_type": TargetScopeType.COMPANY,
            "scope_id": str(self.company.id),
            "financial_period": str(self.period.id),
            "target_value": "250000.0000",
        }
        res_create_denied = self.client.post(url, payload, format="json")
        assert res_create_denied.status_code == status.HTTP_403_FORBIDDEN

        # Create with finance manager (has analytics:configure) -> 201
        self.client.force_authenticate(user=self.user_fin_mgr)
        res_create_ok = self.client.post(url, payload, format="json")
        assert res_create_ok.status_code == status.HTTP_201_CREATED
        target_id = res_create_ok.data["id"]

        # Delete with finance manager -> 204
        res_delete = self.client.delete(f"{url}{target_id}/")
        assert res_delete.status_code == status.HTTP_204_NO_CONTENT

    # 3. Refresh Analytics endpoint (analytics:configure)
    def test_refresh_endpoint_permissions(self):
        url = "/api/v1/analytics/refresh/"
        payload = {
            "financial_period_id": str(self.period.id),
        }

        # 401
        res = self.client.post(url, payload, format="json")
        assert res.status_code == status.HTTP_401_UNAUTHORIZED

        # 403 (auditor has analytics:read, not configure)
        self.client.force_authenticate(user=self.user_auditor)
        res = self.client.post(url, payload, format="json")
        assert res.status_code == status.HTTP_403_FORBIDDEN

        # 200 (finance manager has analytics:configure)
        self.client.force_authenticate(user=self.user_fin_mgr)
        res = self.client.post(url, payload, format="json")
        assert res.status_code == status.HTTP_200_OK
        assert res.data["status"] == "success"

    # 4. Vehicle P&L endpoint (analytics:read)
    def test_vehicle_pnl_endpoint(self):
        url = f"/api/v1/analytics/vehicle-pnl/?financial_period_id={self.period.id}"

        # 403
        self.client.force_authenticate(user=self.user_unprivileged)
        res = self.client.get(url)
        assert res.status_code == status.HTTP_403_FORBIDDEN

        # 200
        self.client.force_authenticate(user=self.user_auditor)
        res = self.client.get(url)
        assert res.status_code == status.HTTP_200_OK
        assert len(res.data) >= 1
        assert "total_revenue" in res.data[0]
        assert "gross_margin" in res.data[0]

    # 5. KPI Summary endpoint (analytics:read)
    def test_kpi_summary_endpoint(self):
        url = f"/api/v1/analytics/kpi-summary/?financial_period_id={self.period.id}"

        self.client.force_authenticate(user=self.user_auditor)
        res = self.client.get(url)
        assert res.status_code == status.HTTP_200_OK
        assert "total_revenue" in res.data
        assert "km_driven" in res.data

    # 6. Compare Periods endpoint (analytics:read)
    def test_compare_periods_endpoint(self):
        period2 = FinancialPeriodFactory(company=self.company, fiscal_year=2026, period_no=2)
        url = (
            f"/api/v1/analytics/compare-periods/?kpi_code=revenue"
            f"&period_a_id={self.period.id}&period_b_id={period2.id}"
        )

        self.client.force_authenticate(user=self.user_auditor)
        res = self.client.get(url)
        assert res.status_code == status.HTTP_200_OK
        assert "change" in res.data

    # 7. Compare Entities endpoint (analytics:read)
    def test_compare_entities_endpoint(self):
        url = (
            f"/api/v1/analytics/compare-entities/?financial_period_id={self.period.id}"
            f"&entity_type=vehicle&kpi_code=revenue"
        )

        self.client.force_authenticate(user=self.user_auditor)
        res = self.client.get(url)
        assert res.status_code == status.HTTP_200_OK
        assert isinstance(res.data, list)

    # 8. Actual vs Target endpoint (analytics:read)
    def test_actual_vs_target_endpoint(self):
        url = f"/api/v1/analytics/actual-vs-target/?financial_period_id={self.period.id}"

        self.client.force_authenticate(user=self.user_auditor)
        res = self.client.get(url)
        assert res.status_code == status.HTTP_200_OK
        assert isinstance(res.data, list)

    # 9. Executive Dashboard endpoint (strictly requires analytics:executive)
    def test_executive_dashboard_endpoint_permissions(self):
        url = f"/api/v1/analytics/executive-dashboard/?financial_period_id={self.period.id}"

        # 401
        res = self.client.get(url)
        assert res.status_code == status.HTTP_401_UNAUTHORIZED

        # 403 for unprivileged
        self.client.force_authenticate(user=self.user_unprivileged)
        res = self.client.get(url)
        assert res.status_code == status.HTTP_403_FORBIDDEN

        # 403 for auditor (has read, but not executive)
        self.client.force_authenticate(user=self.user_auditor)
        res = self.client.get(url)
        assert res.status_code == status.HTTP_403_FORBIDDEN

        # 403 for finance manager (has read + configure, but not executive)
        self.client.force_authenticate(user=self.user_fin_mgr)
        res = self.client.get(url)
        assert res.status_code == status.HTTP_403_FORBIDDEN

        # 200 for management (has analytics:executive)
        self.client.force_authenticate(user=self.user_mgmt)
        res = self.client.get(url)
        assert res.status_code == status.HTTP_200_OK
        assert "revenue" in res.data
        assert "rrr_pipeline" in res.data
        assert "open_exceptions" in res.data
        assert "top_5_customers_by_profit" in res.data
