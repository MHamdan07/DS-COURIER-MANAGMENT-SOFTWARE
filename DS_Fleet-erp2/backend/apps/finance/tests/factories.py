import datetime
from decimal import Decimal
import uuid
import factory
from django.utils import timezone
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
    PostingChargeType,
    PostingEventType,
    PostingRule,
    PostingRuleStatus,
)


class GLAccountFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = GLAccount

    company = factory.SubFactory(CompanyFactory)
    account_code = factory.Sequence(lambda n: f"{1000 + n}")
    name = factory.Sequence(lambda n: f"GL Account {n}")
    account_type = GLAccountType.EXPENSE
    status = GLAccountStatus.ACTIVE


class PostingRuleFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = PostingRule

    company = factory.SubFactory(CompanyFactory)
    event_type = PostingEventType.EXPENSE
    charge_type = None
    expense_category = None
    debit_gl_account = factory.LazyAttribute(lambda o: GLAccountFactory(company=o.company, account_type=GLAccountType.EXPENSE))
    credit_gl_account = factory.LazyAttribute(lambda o: GLAccountFactory(company=o.company, account_type=GLAccountType.LIABILITY))
    status = PostingRuleStatus.ACTIVE


class FinancialPostingFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = FinancialPosting

    company = factory.SubFactory(CompanyFactory)
    posting_no = factory.Sequence(lambda n: f"JV-{n:06d}")
    source_type = FinancialPostingSourceType.EXPENSE
    source_id = factory.LazyFunction(uuid.uuid4)
    posting_date = factory.LazyFunction(datetime.date.today)
    currency = factory.LazyAttribute(lambda o: o.company.base_currency or CurrencyFactory())
    total_debit = Decimal("0.00")
    total_credit = Decimal("0.00")
    status = FinancialPostingStatus.PENDING


class FinancialPostingLineFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = FinancialPostingLine

    financial_posting = factory.SubFactory(FinancialPostingFactory)
    gl_account = factory.LazyAttribute(lambda o: GLAccountFactory(company=o.financial_posting.company))
    debit = Decimal("100.00")
    credit = Decimal("0.00")
    description = "Test Line"


class ARBalanceFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = ARBalance

    customer = factory.SubFactory(CustomerFactory)
    balance_amount = Decimal("5000.00")
    overdue_amount = Decimal("1000.00")
    as_of = factory.LazyFunction(timezone.now)


class APBalanceFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = APBalance

    vendor = factory.SubFactory(VendorFactory)
    balance_amount = Decimal("3000.00")
    as_of = factory.LazyFunction(timezone.now)
