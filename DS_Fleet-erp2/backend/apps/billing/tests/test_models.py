import datetime
from decimal import Decimal
import pytest
from django.db import IntegrityError
from django.test import TestCase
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
from apps.billing.tests.factories import (
    CreditDebitNoteFactory,
    InvoiceFactory,
    InvoiceLineFactory,
)
from apps.masterdata.tests.factories import ContractFactory, CustomerFactory
from apps.platform.tests.factories import BranchFactory, CompanyFactory, CurrencyFactory


@pytest.mark.django_db
class TestBillingModels(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.company = CompanyFactory()
        cls.branch = BranchFactory(company=cls.company)
        cls.customer = CustomerFactory(company=cls.company, owner_branch=cls.branch)
        cls.currency = cls.company.base_currency or CurrencyFactory(company=cls.company)

    def test_invoice_generated_total_amount(self):
        invoice = Invoice.objects.create(
            company=self.company,
            branch=self.branch,
            invoice_no="INV-TEST-001",
            customer=self.customer,
            billing_basis=BillingBasis.JOB,
            invoice_date=datetime.date(2026, 1, 15),
            due_date=datetime.date(2026, 2, 15),
            currency=self.currency,
            subtotal=Decimal("1000.00"),
            discount_amount=Decimal("100.00"),
            tax_amount=Decimal("45.00"),
            status=InvoiceStatus.DRAFT,
        )
        invoice.refresh_from_db()
        # 1000 - 100 + 45 = 945.00
        assert invoice.total_amount == Decimal("945.00")

    def test_invoice_unique_number_per_company(self):
        Invoice.objects.create(
            company=self.company,
            branch=self.branch,
            invoice_no="INV-DUP-01",
            customer=self.customer,
            billing_basis=BillingBasis.JOB,
            invoice_date=datetime.date.today(),
            due_date=datetime.date.today() + datetime.timedelta(days=30),
            currency=self.currency,
        )
        with pytest.raises(IntegrityError):
            Invoice.objects.create(
                company=self.company,
                branch=self.branch,
                invoice_no="INV-DUP-01",
                customer=self.customer,
                billing_basis=BillingBasis.JOB,
                invoice_date=datetime.date.today(),
                due_date=datetime.date.today() + datetime.timedelta(days=30),
                currency=self.currency,
            )

    def test_invoice_due_date_check_constraint(self):
        with pytest.raises(IntegrityError):
            Invoice.objects.create(
                company=self.company,
                branch=self.branch,
                invoice_no="INV-BAD-DATE",
                customer=self.customer,
                billing_basis=BillingBasis.JOB,
                invoice_date=datetime.date(2026, 2, 1),
                due_date=datetime.date(2026, 1, 15),  # due_date < invoice_date fails
                currency=self.currency,
            )

    def test_invoice_rental_period_check_constraint(self):
        # monthly_rental without period_from / period_to fails check constraint
        with pytest.raises(IntegrityError):
            Invoice.objects.create(
                company=self.company,
                branch=self.branch,
                invoice_no="INV-RENTAL-NO-PERIOD",
                customer=self.customer,
                billing_basis=BillingBasis.MONTHLY_RENTAL,
                invoice_date=datetime.date.today(),
                due_date=datetime.date.today() + datetime.timedelta(days=30),
                currency=self.currency,
                period_from=None,
                period_to=None,
            )

    def test_invoice_rental_period_exclusion_constraint(self):
        contract = ContractFactory(company=self.company, customer=self.customer, contract_type="rental")
        # First rental invoice covers Jan 1 to Jan 31
        Invoice.objects.create(
            company=self.company,
            branch=self.branch,
            invoice_no="INV-RENTAL-01",
            customer=self.customer,
            contract=contract,
            billing_basis=BillingBasis.MONTHLY_RENTAL,
            invoice_date=datetime.date(2026, 1, 1),
            due_date=datetime.date(2026, 1, 31),
            period_from=datetime.date(2026, 1, 1),
            period_to=datetime.date(2026, 1, 31),
            currency=self.currency,
            status=InvoiceStatus.APPROVED,
        )

        # Overlapping period (Jan 15 to Feb 15) for the same contract must fail exclusion constraint
        with pytest.raises(IntegrityError):
            Invoice.objects.create(
                company=self.company,
                branch=self.branch,
                invoice_no="INV-RENTAL-02",
                customer=self.customer,
                contract=contract,
                billing_basis=BillingBasis.MONTHLY_RENTAL,
                invoice_date=datetime.date(2026, 1, 15),
                due_date=datetime.date(2026, 2, 15),
                period_from=datetime.date(2026, 1, 15),
                period_to=datetime.date(2026, 2, 15),
                currency=self.currency,
                status=InvoiceStatus.DRAFT,
            )

    def test_invoice_line_generated_amount_and_line_total(self):
        invoice = InvoiceFactory(company=self.company, branch=self.branch, customer=self.customer)
        line = InvoiceLine.objects.create(
            invoice=invoice,
            charge_type=ChargeType.FREIGHT,
            description="Freight charge",
            quantity=Decimal("3.00"),
            rate=Decimal("250.00"),
            discount_amount=Decimal("50.00"),
            tax_amount=Decimal("35.00"),
        )
        line.refresh_from_db()
        # amount = 3 * 250 = 750.00
        assert line.amount == Decimal("750.00")
        # line_total = 750 - 50 + 35 = 735.00
        assert line.line_total == Decimal("735.00")

    def test_invoice_line_discount_check_constraint(self):
        invoice = InvoiceFactory(company=self.company, branch=self.branch, customer=self.customer)
        # discount cannot exceed amount (quantity * rate = 100.00)
        with pytest.raises(IntegrityError):
            InvoiceLine.objects.create(
                invoice=invoice,
                charge_type=ChargeType.OTHER,
                description="Invalid discount",
                quantity=Decimal("1.00"),
                rate=Decimal("100.00"),
                discount_amount=Decimal("150.00"),
            )

    def test_credit_debit_note_generated_total_amount(self):
        invoice = InvoiceFactory(company=self.company, status=InvoiceStatus.APPROVED)
        note = CreditDebitNote.objects.create(
            company=self.company,
            note_no="CN-TEST-001",
            note_type=NoteType.CREDIT,
            invoice=invoice,
            customer=invoice.customer,
            reason="Rate discount",
            amount=Decimal("200.00"),
            tax_amount=Decimal("10.00"),
            status=NoteStatus.DRAFT,
        )
        note.refresh_from_db()
        # total_amount = 200 + 10 = 210.00
        assert note.total_amount == Decimal("210.00")

    def test_note_amount_positive_check_constraint(self):
        invoice = InvoiceFactory(company=self.company, status=InvoiceStatus.APPROVED)
        with pytest.raises(IntegrityError):
            CreditDebitNote.objects.create(
                company=self.company,
                note_no="CN-TEST-FAIL",
                note_type=NoteType.CREDIT,
                invoice=invoice,
                customer=invoice.customer,
                reason="Invalid zero amount",
                amount=Decimal("0.00"),
            )
