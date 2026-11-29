from decimal import Decimal
import pytest
from rest_framework import status
from rest_framework.test import APITestCase
from django.utils import timezone
from apps.platform.models import (
    Company,
    FinancialPeriod,
    Permission,
    Role,
    RolePermission,
    User,
    UserRoleAssignment,
)
from apps.platform.tests.factories import CompanyFactory, CurrencyFactory, UserFactory
from apps.masterdata.models import Customer, Vendor
from apps.masterdata.tests.factories import CustomerFactory, VendorFactory
from apps.finance.models import (
    APBalance,
    ARBalance,
    FinancialPosting,
    FinancialPostingLine,
    FinancialPostingSourceType,
    FinancialPostingStatus,
    GLAccount,
    GLAccountStatus,
    GLAccountType,
    PostingRule,
    PostingRuleStatus,
)
from apps.finance.tests.factories import (
    APBalanceFactory,
    ARBalanceFactory,
    FinancialPostingFactory,
    FinancialPostingLineFactory,
    GLAccountFactory,
    PostingRuleFactory,
)


@pytest.mark.django_db
class TestFinanceAPI(APITestCase):
    @classmethod
    def setUpTestData(cls):
        cls.company = CompanyFactory()
        cls.currency = cls.company.base_currency or CurrencyFactory(code="AED")

        # Seed permissions
        for code, module, action in [
            ("finance:read", "finance", "read"),
            ("finance:configure", "finance", "configure"),
            ("finance:post", "finance", "post"),
            ("billing:read", "billing", "read"),
        ]:
            Permission.objects.update_or_create(code=code, defaults={"module": module, "action": action})

        # Roles
        cls.role_manager, _ = Role.objects.get_or_create(code="finance_manager", defaults={"name": "Finance Manager"})
        cls.role_officer, _ = Role.objects.get_or_create(code="finance_officer", defaults={"name": "Finance Officer"})
        cls.role_auditor, _ = Role.objects.get_or_create(code="auditor", defaults={"name": "Auditor"})

        # Assign role permissions
        for code in ["finance:read", "finance:configure", "finance:post"]:
            p = Permission.objects.get(code=code)
            RolePermission.objects.get_or_create(role=cls.role_manager, permission=p)

        for code in ["finance:read", "finance:post"]:
            p = Permission.objects.get(code=code)
            RolePermission.objects.get_or_create(role=cls.role_officer, permission=p)

        p = Permission.objects.get(code="finance:read")
        RolePermission.objects.get_or_create(role=cls.role_auditor, permission=p)

        # Users
        today = timezone.now().date()
        cls.user_manager = UserFactory()
        UserRoleAssignment.objects.create(user=cls.user_manager, role=cls.role_manager, company=cls.company, valid_from=today)

        cls.user_officer = UserFactory()
        UserRoleAssignment.objects.create(user=cls.user_officer, role=cls.role_officer, company=cls.company, valid_from=today)

        cls.user_auditor = UserFactory()
        UserRoleAssignment.objects.create(user=cls.user_auditor, role=cls.role_auditor, company=cls.company, valid_from=today)

        cls.user_unprivileged = UserFactory()

        # Objects
        cls.gl1 = GLAccountFactory(company=cls.company, account_code="1100", name="AR", account_type=GLAccountType.ASSET)
        cls.gl2 = GLAccountFactory(company=cls.company, account_code="4100", name="Freight Rev", account_type=GLAccountType.REVENUE)
        cls.rule1 = PostingRuleFactory(company=cls.company, debit_gl_account=cls.gl1, credit_gl_account=cls.gl2)
        cls.posting1 = FinancialPostingFactory(company=cls.company)
        cls.posting_line1 = FinancialPostingLineFactory(
            financial_posting=cls.posting1,
            gl_account=cls.gl1,
            debit=Decimal("100.00"),
            credit=Decimal("0.00"),
        )
        cls.customer = CustomerFactory(company=cls.company, credit_limit=Decimal("10000.00"))
        cls.vendor = VendorFactory(company=cls.company)
        cls.ar1 = ARBalanceFactory(customer=cls.customer, balance_amount=Decimal("1500.00"))
        cls.ap1 = APBalanceFactory(vendor=cls.vendor, balance_amount=Decimal("800.00"))

    # =========================================================================
    # GL Accounts Endpoint Permissions (401 / 403 / 200 or 201)
    # =========================================================================

    def test_gl_accounts_list_endpoint_permissions(self):
        url = "/api/v1/finance/gl-accounts/"
        # 401 Unauthorized
        res_unauth = self.client.get(url)
        assert res_unauth.status_code == status.HTTP_401_UNAUTHORIZED

        # 403 Forbidden (no finance:read)
        self.client.force_authenticate(user=self.user_unprivileged)
        res_unpriv = self.client.get(url)
        assert res_unpriv.status_code == status.HTTP_403_FORBIDDEN

        # 200 OK (auditor has finance:read)
        self.client.force_authenticate(user=self.user_auditor)
        res_ok = self.client.get(url)
        assert res_ok.status_code == status.HTTP_200_OK

    def test_gl_accounts_retrieve_endpoint_permissions(self):
        url = f"/api/v1/finance/gl-accounts/{self.gl1.id}/"
        # 401 Unauthorized
        res_unauth = self.client.get(url)
        assert res_unauth.status_code == status.HTTP_401_UNAUTHORIZED

        # 403 Forbidden
        self.client.force_authenticate(user=self.user_unprivileged)
        res_unpriv = self.client.get(url)
        assert res_unpriv.status_code == status.HTTP_403_FORBIDDEN

        # 200 OK
        self.client.force_authenticate(user=self.user_auditor)
        res_ok = self.client.get(url)
        assert res_ok.status_code == status.HTTP_200_OK
        assert res_ok.data["account_code"] == "1100"

    def test_gl_accounts_create_endpoint_permissions(self):
        url = "/api/v1/finance/gl-accounts/"
        payload = {
            "company": str(self.company.id),
            "account_code": "2150",
            "name": "Accrued Expenses",
            "account_type": "liability",
        }
        # 401 Unauthorized
        res_unauth = self.client.post(url, payload)
        assert res_unauth.status_code == status.HTTP_401_UNAUTHORIZED

        # 403 Forbidden for unprivileged
        self.client.force_authenticate(user=self.user_unprivileged)
        res_unpriv = self.client.post(url, payload)
        assert res_unpriv.status_code == status.HTTP_403_FORBIDDEN

        # 403 Forbidden for auditor (has finance:read, lacks finance:configure)
        self.client.force_authenticate(user=self.user_auditor)
        res_auditor = self.client.post(url, payload)
        assert res_auditor.status_code == status.HTTP_403_FORBIDDEN

        # 201 Created for manager (has finance:configure)
        self.client.force_authenticate(user=self.user_manager)
        res_ok = self.client.post(url, payload)
        assert res_ok.status_code == status.HTTP_201_CREATED
        assert res_ok.data["account_code"] == "2150"

    def test_gl_accounts_update_endpoint_permissions(self):
        url = f"/api/v1/finance/gl-accounts/{self.gl1.id}/"
        payload = {"name": "Accounts Receivable Updated"}

        # 401 Unauthorized
        res_unauth = self.client.patch(url, payload)
        assert res_unauth.status_code == status.HTTP_401_UNAUTHORIZED

        # 403 Forbidden for unprivileged
        self.client.force_authenticate(user=self.user_unprivileged)
        res_unpriv = self.client.patch(url, payload)
        assert res_unpriv.status_code == status.HTTP_403_FORBIDDEN

        # 403 Forbidden for auditor (lacks finance:configure)
        self.client.force_authenticate(user=self.user_auditor)
        res_auditor = self.client.patch(url, payload)
        assert res_auditor.status_code == status.HTTP_403_FORBIDDEN

        # 200 OK for manager
        self.client.force_authenticate(user=self.user_manager)
        res_ok = self.client.patch(url, payload)
        assert res_ok.status_code == status.HTTP_200_OK
        assert res_ok.data["name"] == "Accounts Receivable Updated"

    def test_gl_accounts_delete_not_allowed(self):
        self.client.force_authenticate(user=self.user_manager)
        res_del = self.client.delete(f"/api/v1/finance/gl-accounts/{self.gl1.id}/")
        assert res_del.status_code == status.HTTP_405_METHOD_NOT_ALLOWED

    # =========================================================================
    # Posting Rules Endpoint Permissions (401 / 403 / 200 or 201)
    # =========================================================================

    def test_posting_rules_list_endpoint_permissions(self):
        url = "/api/v1/finance/posting-rules/"
        # 401 Unauthorized
        res_unauth = self.client.get(url)
        assert res_unauth.status_code == status.HTTP_401_UNAUTHORIZED

        # 403 Forbidden
        self.client.force_authenticate(user=self.user_unprivileged)
        res_unpriv = self.client.get(url)
        assert res_unpriv.status_code == status.HTTP_403_FORBIDDEN

        # 200 OK
        self.client.force_authenticate(user=self.user_auditor)
        res_ok = self.client.get(url)
        assert res_ok.status_code == status.HTTP_200_OK

    def test_posting_rules_retrieve_endpoint_permissions(self):
        url = f"/api/v1/finance/posting-rules/{self.rule1.id}/"
        # 401 Unauthorized
        res_unauth = self.client.get(url)
        assert res_unauth.status_code == status.HTTP_401_UNAUTHORIZED

        # 403 Forbidden
        self.client.force_authenticate(user=self.user_unprivileged)
        res_unpriv = self.client.get(url)
        assert res_unpriv.status_code == status.HTTP_403_FORBIDDEN

        # 200 OK
        self.client.force_authenticate(user=self.user_auditor)
        res_ok = self.client.get(url)
        assert res_ok.status_code == status.HTTP_200_OK

    def test_posting_rules_create_endpoint_permissions(self):
        url = "/api/v1/finance/posting-rules/"
        payload = {
            "company": str(self.company.id),
            "event_type": "fuel",
            "debit_gl_account": str(self.gl2.id),
            "credit_gl_account": str(self.gl1.id),
        }
        # 401 Unauthorized
        res_unauth = self.client.post(url, payload)
        assert res_unauth.status_code == status.HTTP_401_UNAUTHORIZED

        # 403 Forbidden for unprivileged
        self.client.force_authenticate(user=self.user_unprivileged)
        res_unpriv = self.client.post(url, payload)
        assert res_unpriv.status_code == status.HTTP_403_FORBIDDEN

        # 403 Forbidden for auditor (lacks finance:configure)
        self.client.force_authenticate(user=self.user_auditor)
        res_auditor = self.client.post(url, payload)
        assert res_auditor.status_code == status.HTTP_403_FORBIDDEN

        # 201 Created for manager
        self.client.force_authenticate(user=self.user_manager)
        res_ok = self.client.post(url, payload)
        assert res_ok.status_code == status.HTTP_201_CREATED

    def test_posting_rules_update_endpoint_permissions(self):
        url = f"/api/v1/finance/posting-rules/{self.rule1.id}/"
        payload = {"status": "inactive"}

        # 401 Unauthorized
        res_unauth = self.client.patch(url, payload)
        assert res_unauth.status_code == status.HTTP_401_UNAUTHORIZED

        # 403 Forbidden for unprivileged
        self.client.force_authenticate(user=self.user_unprivileged)
        res_unpriv = self.client.patch(url, payload)
        assert res_unpriv.status_code == status.HTTP_403_FORBIDDEN

        # 403 Forbidden for auditor (lacks finance:configure)
        self.client.force_authenticate(user=self.user_auditor)
        res_auditor = self.client.patch(url, payload)
        assert res_auditor.status_code == status.HTTP_403_FORBIDDEN

        # 200 OK for manager
        self.client.force_authenticate(user=self.user_manager)
        res_ok = self.client.patch(url, payload)
        assert res_ok.status_code == status.HTTP_200_OK
        assert res_ok.data["status"] == "inactive"

    def test_posting_rules_delete_not_allowed(self):
        self.client.force_authenticate(user=self.user_manager)
        res_del = self.client.delete(f"/api/v1/finance/posting-rules/{self.rule1.id}/")
        assert res_del.status_code == status.HTTP_405_METHOD_NOT_ALLOWED

    # =========================================================================
    # Financial Postings Endpoint Permissions (401 / 403 / 200)
    # =========================================================================

    def test_financial_postings_list_endpoint_permissions(self):
        url = "/api/v1/finance/postings/"
        # 401 Unauthorized
        res_unauth = self.client.get(url)
        assert res_unauth.status_code == status.HTTP_401_UNAUTHORIZED

        # 403 Forbidden
        self.client.force_authenticate(user=self.user_unprivileged)
        res_unpriv = self.client.get(url)
        assert res_unpriv.status_code == status.HTTP_403_FORBIDDEN

        # 200 OK
        self.client.force_authenticate(user=self.user_auditor)
        res_ok = self.client.get(url)
        assert res_ok.status_code == status.HTTP_200_OK

    def test_financial_postings_retrieve_endpoint_permissions(self):
        url = f"/api/v1/finance/postings/{self.posting1.id}/"
        # 401 Unauthorized
        res_unauth = self.client.get(url)
        assert res_unauth.status_code == status.HTTP_401_UNAUTHORIZED

        # 403 Forbidden
        self.client.force_authenticate(user=self.user_unprivileged)
        res_unpriv = self.client.get(url)
        assert res_unpriv.status_code == status.HTTP_403_FORBIDDEN

        # 200 OK
        self.client.force_authenticate(user=self.user_auditor)
        res_ok = self.client.get(url)
        assert res_ok.status_code == status.HTTP_200_OK

    def test_financial_postings_post_method_not_allowed(self):
        self.client.force_authenticate(user=self.user_auditor)
        res = self.client.post("/api/v1/finance/postings/", {"company": str(self.company.id)})
        assert res.status_code == status.HTTP_405_METHOD_NOT_ALLOWED

    def test_financial_postings_retry_action_permissions(self):
        failed_p = FinancialPosting.objects.create(
            company=self.company,
            posting_no="JV-FAIL-RETRY-02",
            source_type=FinancialPostingSourceType.INVOICE,
            source_id=self.customer.id,
            posting_date=timezone.now().date(),
            currency=self.currency,
            total_debit=Decimal("0.00"),
            total_credit=Decimal("0.00"),
            status=FinancialPostingStatus.FAILED,
            error_message="Test failure",
        )
        url = f"/api/v1/finance/postings/{failed_p.id}/retry/"

        # 401 Unauthorized
        res_unauth = self.client.post(url)
        assert res_unauth.status_code == status.HTTP_401_UNAUTHORIZED

        # 403 Forbidden for unprivileged
        self.client.force_authenticate(user=self.user_unprivileged)
        res_unpriv = self.client.post(url)
        assert res_unpriv.status_code == status.HTTP_403_FORBIDDEN

        # 403 Forbidden for auditor (lacks finance:post)
        self.client.force_authenticate(user=self.user_auditor)
        res_auditor = self.client.post(url)
        assert res_auditor.status_code == status.HTTP_403_FORBIDDEN

        # 200 OK for officer (has finance:post)
        self.client.force_authenticate(user=self.user_officer)
        res_ok = self.client.post(url)
        assert res_ok.status_code == status.HTTP_200_OK

    # =========================================================================
    # Financial Posting Lines Endpoint Permissions (401 / 403 / 200)
    # =========================================================================

    def test_financial_posting_lines_list_endpoint_permissions(self):
        url = "/api/v1/finance/posting-lines/"
        # 401 Unauthorized
        res_unauth = self.client.get(url)
        assert res_unauth.status_code == status.HTTP_401_UNAUTHORIZED

        # 403 Forbidden
        self.client.force_authenticate(user=self.user_unprivileged)
        res_unpriv = self.client.get(url)
        assert res_unpriv.status_code == status.HTTP_403_FORBIDDEN

        # 200 OK
        self.client.force_authenticate(user=self.user_auditor)
        res_ok = self.client.get(url)
        assert res_ok.status_code == status.HTTP_200_OK

    def test_financial_posting_lines_retrieve_endpoint_permissions(self):
        url = f"/api/v1/finance/posting-lines/{self.posting_line1.id}/"
        # 401 Unauthorized
        res_unauth = self.client.get(url)
        assert res_unauth.status_code == status.HTTP_401_UNAUTHORIZED

        # 403 Forbidden
        self.client.force_authenticate(user=self.user_unprivileged)
        res_unpriv = self.client.get(url)
        assert res_unpriv.status_code == status.HTTP_403_FORBIDDEN

        # 200 OK
        self.client.force_authenticate(user=self.user_auditor)
        res_ok = self.client.get(url)
        assert res_ok.status_code == status.HTTP_200_OK

    # =========================================================================
    # AR Balances Endpoint Permissions (401 / 403 / 200)
    # =========================================================================

    def test_ar_balances_list_endpoint_permissions(self):
        url = "/api/v1/finance/ar-balances/"
        # 401 Unauthorized
        res_unauth = self.client.get(url)
        assert res_unauth.status_code == status.HTTP_401_UNAUTHORIZED

        # 403 Forbidden
        self.client.force_authenticate(user=self.user_unprivileged)
        res_unpriv = self.client.get(url)
        assert res_unpriv.status_code == status.HTTP_403_FORBIDDEN

        # 200 OK
        self.client.force_authenticate(user=self.user_auditor)
        res_ok = self.client.get(url)
        assert res_ok.status_code == status.HTTP_200_OK

    def test_ar_balances_retrieve_endpoint_permissions(self):
        url = f"/api/v1/finance/ar-balances/{self.ar1.id}/"
        # 401 Unauthorized
        res_unauth = self.client.get(url)
        assert res_unauth.status_code == status.HTTP_401_UNAUTHORIZED

        # 403 Forbidden
        self.client.force_authenticate(user=self.user_unprivileged)
        res_unpriv = self.client.get(url)
        assert res_unpriv.status_code == status.HTTP_403_FORBIDDEN

        # 200 OK
        self.client.force_authenticate(user=self.user_auditor)
        res_ok = self.client.get(url)
        assert res_ok.status_code == status.HTTP_200_OK

    # =========================================================================
    # AP Balances Endpoint Permissions (401 / 403 / 200)
    # =========================================================================

    def test_ap_balances_list_endpoint_permissions(self):
        url = "/api/v1/finance/ap-balances/"
        # 401 Unauthorized
        res_unauth = self.client.get(url)
        assert res_unauth.status_code == status.HTTP_401_UNAUTHORIZED

        # 403 Forbidden
        self.client.force_authenticate(user=self.user_unprivileged)
        res_unpriv = self.client.get(url)
        assert res_unpriv.status_code == status.HTTP_403_FORBIDDEN

        # 200 OK
        self.client.force_authenticate(user=self.user_auditor)
        res_ok = self.client.get(url)
        assert res_ok.status_code == status.HTTP_200_OK

    def test_ap_balances_retrieve_endpoint_permissions(self):
        url = f"/api/v1/finance/ap-balances/{self.ap1.id}/"
        # 401 Unauthorized
        res_unauth = self.client.get(url)
        assert res_unauth.status_code == status.HTTP_401_UNAUTHORIZED

        # 403 Forbidden
        self.client.force_authenticate(user=self.user_unprivileged)
        res_unpriv = self.client.get(url)
        assert res_unpriv.status_code == status.HTTP_403_FORBIDDEN

        # 200 OK
        self.client.force_authenticate(user=self.user_auditor)
        res_ok = self.client.get(url)
        assert res_ok.status_code == status.HTTP_200_OK

    # =========================================================================
    # Customer Credit Position Endpoint Permissions (401 / 403 / 200)
    # =========================================================================

    def test_customer_credit_position_endpoint_permissions(self):
        url = f"/api/v1/finance/customer-credit-position/{self.customer.id}/"
        # 401 Unauthorized
        res_unauth = self.client.get(url)
        assert res_unauth.status_code == status.HTTP_401_UNAUTHORIZED

        # 403 Forbidden
        self.client.force_authenticate(user=self.user_unprivileged)
        res_unpriv = self.client.get(url)
        assert res_unpriv.status_code == status.HTTP_403_FORBIDDEN

        # 200 OK (auditor has finance:read)
        self.client.force_authenticate(user=self.user_auditor)
        res_ok = self.client.get(url)
        assert res_ok.status_code == status.HTTP_200_OK
        assert Decimal(res_ok.data["credit_limit"]) == Decimal("10000.00")
        assert Decimal(res_ok.data["ar_balance"]) == Decimal("1500.00")
