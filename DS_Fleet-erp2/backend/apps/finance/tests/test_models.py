from decimal import Decimal
import pytest
from django.db import IntegrityError, transaction
from django.test import TestCase
from apps.platform.tests.factories import CompanyFactory, CurrencyFactory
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
class TestFinanceModels(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.company = CompanyFactory()
        cls.currency = cls.company.base_currency or CurrencyFactory(code="AED")

    def test_gl_account_creation_and_str(self):
        acc = GLAccountFactory(
            company=self.company,
            account_code="1100",
            name="Accounts Receivable",
            account_type=GLAccountType.ASSET,
        )
        assert str(acc) == "1100 - Accounts Receivable"

    def test_gl_account_unique_code_per_company(self):
        GLAccountFactory(company=self.company, account_code="1100")
        with pytest.raises(IntegrityError):
            with transaction.atomic():
                GLAccount.objects.create(
                    company=self.company,
                    account_code="1100",
                    name="Duplicate Code",
                    account_type=GLAccountType.ASSET,
                )

    def test_posting_rule_diff_accounts_constraint(self):
        acc = GLAccountFactory(company=self.company)
        with pytest.raises(IntegrityError):
            with transaction.atomic():
                PostingRule.objects.create(
                    company=self.company,
                    event_type="expense",
                    debit_gl_account=acc,
                    credit_gl_account=acc,
                )

    def test_financial_posting_balance_constraint(self):
        # Balanced posting is allowed
        p = FinancialPostingFactory(
            company=self.company,
            total_debit=Decimal("150.00"),
            total_credit=Decimal("150.00"),
            status=FinancialPostingStatus.PENDING,
        )
        assert p.id is not None

        # Unbalanced posting with pending status violates check constraint
        with pytest.raises(IntegrityError):
            with transaction.atomic():
                FinancialPosting.objects.create(
                    company=self.company,
                    posting_no="JV-UNBAL",
                    source_type=FinancialPostingSourceType.EXPENSE,
                    source_id=p.source_id,
                    posting_date=p.posting_date,
                    currency=self.currency,
                    total_debit=Decimal("150.00"),
                    total_credit=Decimal("100.00"),
                    status=FinancialPostingStatus.PENDING,
                )

        # Unbalanced posting with 'failed' status is allowed
        failed_p = FinancialPosting.objects.create(
            company=self.company,
            posting_no="JV-FAIL-TEST",
            source_type=FinancialPostingSourceType.INVOICE,
            source_id=p.source_id,
            posting_date=p.posting_date,
            currency=self.currency,
            total_debit=Decimal("150.00"),
            total_credit=Decimal("0.00"),
            status=FinancialPostingStatus.FAILED,
            error_message="Test failure",
        )
        assert failed_p.id is not None

    def test_posting_line_debit_credit_constraint(self):
        p = FinancialPostingFactory(company=self.company)
        acc = GLAccountFactory(company=self.company)

        # Both positive violates constraint
        with pytest.raises(IntegrityError):
            with transaction.atomic():
                FinancialPostingLine.objects.create(
                    financial_posting=p,
                    gl_account=acc,
                    debit=Decimal("50.00"),
                    credit=Decimal("50.00"),
                )

        # Both zero violates constraint
        with pytest.raises(IntegrityError):
            with transaction.atomic():
                FinancialPostingLine.objects.create(
                    financial_posting=p,
                    gl_account=acc,
                    debit=Decimal("0.00"),
                    credit=Decimal("0.00"),
                )

    def test_ar_ap_balance_models(self):
        cust = CustomerFactory(company=self.company)
        ar = ARBalanceFactory(customer=cust, balance_amount=Decimal("1200.50"), overdue_amount=Decimal("200.00"))
        assert ar.customer == cust
        assert "1200.50" in str(ar)

        ven = VendorFactory(company=self.company)
        ap = APBalanceFactory(vendor=ven, balance_amount=Decimal("850.00"))
        assert ap.vendor == ven
        assert "850.00" in str(ap)
