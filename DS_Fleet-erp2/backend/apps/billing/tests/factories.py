import datetime
from decimal import Decimal
import factory
from apps.billing.models import (
    BillingBasis,
    ChargeType,
    CreditDebitNote,
    Invoice,
    InvoiceLine,
    InvoiceStatus,
    NoteStatus,
    NoteType,
)
from apps.masterdata.tests.factories import CustomerFactory
from apps.platform.tests.factories import BranchFactory, CompanyFactory, CurrencyFactory


class InvoiceFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = Invoice

    company = factory.SubFactory(CompanyFactory)
    branch = factory.LazyAttribute(lambda o: BranchFactory(company=o.company))
    customer = factory.LazyAttribute(lambda o: CustomerFactory(company=o.company, owner_branch=o.branch))
    invoice_no = factory.Sequence(lambda n: f"INV-{n:04d}")
    billing_basis = BillingBasis.JOB
    invoice_date = factory.LazyFunction(datetime.date.today)
    due_date = factory.LazyAttribute(lambda o: o.invoice_date + datetime.timedelta(days=30))
    currency = factory.LazyAttribute(lambda o: o.company.base_currency or CurrencyFactory(company=o.company))
    subtotal = Decimal("0.00")
    discount_amount = Decimal("0.00")
    tax_amount = Decimal("0.00")
    status = InvoiceStatus.DRAFT


class InvoiceLineFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = InvoiceLine

    invoice = factory.SubFactory(InvoiceFactory)
    charge_type = ChargeType.FREIGHT
    description = factory.Sequence(lambda n: f"Line {n}")
    quantity = Decimal("1.00")
    rate = Decimal("100.00")
    discount_amount = Decimal("0.00")
    tax_amount = Decimal("0.00")


class CreditDebitNoteFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = CreditDebitNote

    company = factory.SubFactory(CompanyFactory)
    invoice = factory.LazyAttribute(lambda o: InvoiceFactory(company=o.company, status=InvoiceStatus.APPROVED))
    customer = factory.LazyAttribute(lambda o: o.invoice.customer)
    note_no = factory.Sequence(lambda n: f"NOTE-{n:04d}")
    note_type = NoteType.CREDIT
    reason = "Rate correction"
    amount = Decimal("50.00")
    tax_amount = Decimal("2.50")
    status = NoteStatus.DRAFT
