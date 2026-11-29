import calendar
import datetime
from decimal import Decimal
import pytest
from django.utils import timezone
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
from apps.billing.services import (
    add_invoice_line,
    cancel_invoice,
    cancel_note,
    create_blank_invoice,
    create_invoice_from_jobs,
    create_monthly_invoices,
    create_note,
    create_rental_invoice,
    get_available_credit_limit,
    get_invoice_balance,
    mark_invoice_posted,
    mark_note_posted,
    recalc_invoice_totals,
    set_line_discount,
    submit_invoice,
    submit_note,
)
from apps.masterdata.models import Contract, Customer, RateCard, RateCardLine
from apps.masterdata.tests.factories import (
    ContractFactory,
    CustomerFactory,
    RateCardFactory,
    VehicleTypeFactory,
)
from apps.operations.models import Job, JobCharge, JobStatus, RRRStatus, Trip, TripStatus
from apps.operations.services.trip_service import transition_trip_status
from apps.operations.tests.factories import (
    JobChargeFactory,
    JobFactory,
    RRRFactory,
    RRRLineFactory,
    TripFactory,
)
from apps.platform.models import (
    ApprovalRequest,
    ApprovalRule,
    Branch,
    Company,
    Currency,
    FinancialPeriod,
    NumberSequence,
    TaxCode,
    User,
)
from django.test import TestCase
from apps.platform.tests.factories import BranchFactory, CompanyFactory, CurrencyFactory, UserFactory
from core.exceptions import BusinessRuleViolation


@pytest.mark.django_db
class TestBillingServices(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.company = CompanyFactory()
        cls.branch = BranchFactory(company=cls.company, code="DXB")
        cls.currency = CurrencyFactory(company=cls.company, code="AED")
        cls.company.base_currency = cls.currency
        cls.company.save()

        cls.tax_code = TaxCode.objects.create(
            company=cls.company,
            code="VAT5",
            name="5% Standard VAT",
            rate_percent=Decimal("5.0000"),
            valid_from=datetime.date(2020, 1, 1),
            status="active",
        )

        cls.customer = CustomerFactory(
            company=cls.company,
            owner_branch=cls.branch,
            currency=cls.currency,
            default_tax_code=cls.tax_code,
            payment_terms_days=30,
            billing_cycle="monthly",
        )

        cls.user = UserFactory()
        cls.user.is_superuser = True

        # Number sequences
        for doc_type, prefix in [
            ("invoice", f"{cls.branch.code}-INV"),
            ("credit_note", f"{cls.branch.code}-CN"),
            ("debit_note", f"{cls.branch.code}-DN"),
        ]:
            NumberSequence.objects.create(
                company=cls.company,
                branch=cls.branch,
                document_type=doc_type,
                fiscal_year=2026,
                prefix=prefix,
                padding=4,
                reset_policy="yearly",
                next_number=1,
            )

    def test_create_invoice_from_jobs_success_and_auto_approve(self):
        """
        Two trip_closed jobs -> one line per charge, totals and VAT correct,
        auto-approve -> invoice approved and jobs invoiced.
        """
        rrr = RRRFactory(company=self.company, branch=self.branch, customer=self.customer)
        job1 = JobFactory(
            company=self.company,
            branch=self.branch,
            customer=self.customer,
            rrr=rrr,
            status=JobStatus.TRIP_CLOSED,
        )
        job2 = JobFactory(
            company=self.company,
            branch=self.branch,
            customer=self.customer,
            rrr=rrr,
            status=JobStatus.TRIP_CLOSED,
        )

        # Charges: Job1 = 1x500 (500), Job2 = 2x300 (600) -> subtotal = 1100.00
        ch1 = JobChargeFactory(job=job1, quantity=Decimal("1.00"), rate=Decimal("500.00"))
        ch2 = JobChargeFactory(job=job2, quantity=Decimal("2.00"), rate=Decimal("300.00"))

        trip1 = TripFactory(job=job1, company=self.company, branch=self.branch, status=TripStatus.VERIFIED)
        trip2 = TripFactory(job=job2, company=self.company, branch=self.branch, status=TripStatus.VERIFIED)

        inv_date = datetime.date(2026, 3, 15)
        invoice = create_invoice_from_jobs(
            customer=self.customer,
            job_ids=[job1.id, job2.id],
            invoice_date=inv_date,
            billing_basis=BillingBasis.JOB,
            user=self.user,
        )

        assert invoice.status == InvoiceStatus.DRAFT
        assert invoice.lines.count() == 2
        assert invoice.subtotal == Decimal("1100.00")
        assert invoice.discount_amount == Decimal("0.00")
        # 5% of 1100 = 55.00
        assert invoice.tax_amount == Decimal("55.00")
        assert invoice.total_amount == Decimal("1155.00")
        assert invoice.due_date == inv_date + datetime.timedelta(days=30)

        # Lines check
        l1 = invoice.lines.get(job_id=job1.id)
        assert l1.trip_id == trip1.id
        assert l1.amount == Decimal("500.00")
        assert l1.tax_amount == Decimal("25.00")
        assert l1.line_total == Decimal("525.00")

        l2 = invoice.lines.get(job_id=job2.id)
        assert l2.trip_id == trip2.id
        assert l2.amount == Decimal("600.00")
        assert l2.tax_amount == Decimal("30.00")
        assert l2.line_total == Decimal("630.00")

        # Submit invoice (no approval rule -> auto-approves)
        submitted = submit_invoice(invoice.id, user=self.user)
        assert submitted.status == InvoiceStatus.APPROVED

        # Jobs must be transitioned to 'invoiced'
        job1.refresh_from_db()
        job2.refresh_from_db()
        assert job1.status == JobStatus.INVOICED
        assert job2.status == JobStatus.INVOICED

        # RRR should be synced to completed
        rrr.refresh_from_db()
        assert rrr.status == RRRStatus.COMPLETED

    def test_invoicing_same_job_again_refused(self):
        """Invoicing the same job again is refused."""
        job = JobFactory(
            company=self.company,
            branch=self.branch,
            customer=self.customer,
            status=JobStatus.TRIP_CLOSED,
        )
        JobChargeFactory(job=job, quantity=Decimal("1.00"), rate=Decimal("400.00"))

        create_invoice_from_jobs(
            customer=self.customer,
            job_ids=[job.id],
            invoice_date=datetime.date(2026, 3, 1),
            user=self.user,
        )

        # Attempt to invoice same job again
        with pytest.raises(BusinessRuleViolation, match="already billed"):
            create_invoice_from_jobs(
                customer=self.customer,
                job_ids=[job.id],
                invoice_date=datetime.date(2026, 3, 2),
                user=self.user,
            )

    def test_non_trip_closed_job_refused(self):
        """Invoicing a job not in 'trip_closed' status is refused."""
        job = JobFactory(
            company=self.company,
            branch=self.branch,
            customer=self.customer,
            status=JobStatus.DELIVERED,
        )
        JobChargeFactory(job=job, quantity=Decimal("1.00"), rate=Decimal("200.00"))

        with pytest.raises(BusinessRuleViolation, match="trip_closed"):
            create_invoice_from_jobs(
                customer=self.customer,
                job_ids=[job.id],
                user=self.user,
            )

    def test_job_without_charges_refused(self):
        """Job with no charges cannot be invoiced."""
        job = JobFactory(
            company=self.company,
            branch=self.branch,
            customer=self.customer,
            status=JobStatus.TRIP_CLOSED,
        )

        with pytest.raises(BusinessRuleViolation, match="has no charges"):
            create_invoice_from_jobs(
                customer=self.customer,
                job_ids=[job.id],
                user=self.user,
            )

    def test_create_monthly_invoices(self):
        """create_monthly_invoices groups jobs by customer and branch for trips in period."""
        job = JobFactory(
            company=self.company,
            branch=self.branch,
            customer=self.customer,
            status=JobStatus.TRIP_CLOSED,
        )
        JobChargeFactory(job=job, quantity=Decimal("1.00"), rate=Decimal("700.00"))

        trip_end = datetime.datetime(2026, 3, 20, 14, 0, tzinfo=datetime.timezone.utc)
        TripFactory(
            job=job,
            company=self.company,
            branch=self.branch,
            status=TripStatus.VERIFIED,
            end_at=trip_end,
        )

        invoices = create_monthly_invoices(
            company=self.company,
            period_from=datetime.date(2026, 3, 1),
            period_to=datetime.date(2026, 3, 31),
            invoice_date=datetime.date(2026, 3, 31),
            user=self.user,
        )
        assert len(invoices) == 1
        assert invoices[0].customer_id == self.customer.id
        assert invoices[0].period_from == datetime.date(2026, 3, 1)
        assert invoices[0].period_to == datetime.date(2026, 3, 31)

    def test_rental_invoice_creation_and_duplicate_refusal(self):
        """
        create_rental_invoice creates lines from active rate card, validates periods,
        and refuses overlapping invoices.
        """
        contract = ContractFactory(
            company=self.company,
            customer=self.customer,
            contract_type="rental",
            status="active",
        )
        rate_card = RateCardFactory(
            contract=contract,
            status="active",
            valid_from=datetime.date(2026, 1, 1),
        )
        v_type = VehicleTypeFactory()
        RateCardLine.objects.create(
            rate_card=rate_card,
            vehicle_type=v_type,
            charge_type="rental",
            unit="per_month",
            rate=Decimal("5000.00"),
        )
        RateCardLine.objects.create(
            rate_card=rate_card,
            vehicle_type=v_type,
            charge_type="parking",
            unit="per_day",
            rate=Decimal("50.00"),
        )

        period_from = datetime.date(2026, 2, 1)
        period_to = datetime.date(2026, 2, 28)

        inv = create_rental_invoice(
            contract=contract,
            period_from=period_from,
            period_to=period_to,
            invoice_date=datetime.date(2026, 2, 28),
            branch=self.branch,
            user=self.user,
        )

        assert inv.billing_basis == BillingBasis.MONTHLY_RENTAL
        assert inv.lines.count() == 2
        lines = list(inv.lines.order_by("charge_type"))
        # Parking: 28 days * 50 = 1400.00
        parking_line = next(l for l in lines if l.charge_type == "parking")
        assert parking_line.quantity == Decimal("28.00")
        assert parking_line.amount == Decimal("1400.00")
        # Rental: 1 month * 5000 = 5000.00
        rental_line = next(l for l in lines if l.charge_type == "rental")
        assert rental_line.quantity == Decimal("1.00")
        assert rental_line.amount == Decimal("5000.00")

        # Refuse second rental invoice for the same period
        with pytest.raises(BusinessRuleViolation, match="Overlapping rental invoice"):
            create_rental_invoice(
                contract=contract,
                period_from=datetime.date(2026, 2, 15),
                period_to=datetime.date(2026, 3, 15),
                branch=self.branch,
                user=self.user,
            )

    def test_rental_per_month_partial_month_refused(self):
        """per_month rental period with partial month is refused."""
        contract = ContractFactory(
            company=self.company,
            customer=self.customer,
            contract_type="rental",
            status="active",
        )
        rate_card = RateCardFactory(
            contract=contract,
            status="active",
            valid_from=datetime.date(2026, 1, 1),
        )
        v_type = VehicleTypeFactory()
        RateCardLine.objects.create(
            rate_card=rate_card,
            vehicle_type=v_type,
            charge_type="rental",
            unit="per_month",
            rate=Decimal("4000.00"),
        )

        # Starts on Jan 5 (not 1st) -> refused
        with pytest.raises(BusinessRuleViolation, match="must start on the 1st"):
            create_rental_invoice(
                contract=contract,
                period_from=datetime.date(2026, 1, 5),
                period_to=datetime.date(2026, 1, 31),
                branch=self.branch,
                user=self.user,
            )

        # Ends on Jan 20 (not end of month) -> refused
        with pytest.raises(BusinessRuleViolation, match="must end on the last day"):
            create_rental_invoice(
                contract=contract,
                period_from=datetime.date(2026, 1, 1),
                period_to=datetime.date(2026, 1, 20),
                branch=self.branch,
                user=self.user,
            )

    def test_credit_note_balance_limit_and_reduction(self):
        """Credit note above balance refused and a smaller one reduces the balance."""
        job = JobFactory(
            company=self.company,
            branch=self.branch,
            customer=self.customer,
            status=JobStatus.TRIP_CLOSED,
        )
        JobChargeFactory(job=job, quantity=Decimal("1.00"), rate=Decimal("1000.00"))
        TripFactory(job=job, status=TripStatus.VERIFIED)

        invoice = create_invoice_from_jobs(
            customer=self.customer,
            job_ids=[job.id],
            invoice_date=datetime.date(2026, 3, 1),
            user=self.user,
        )
        # Total = 1000 + 5% tax = 1050.00
        submit_invoice(invoice.id, user=self.user)
        invoice.refresh_from_db()
        assert invoice.status == InvoiceStatus.APPROVED
        assert get_invoice_balance(invoice.id) == Decimal("1050.00")

        # Exceeding credit note refused: amount 1100 + tax > 1050
        with pytest.raises(BusinessRuleViolation, match="exceeds"):
            create_note(
                invoice_id=invoice.id,
                note_type=NoteType.CREDIT,
                amount=Decimal("1100.00"),
                reason="Excess refund",
                user=self.user,
            )

        # Valid smaller credit note: amount 200 + 5% tax (10) = 210.00
        note = create_note(
            invoice_id=invoice.id,
            note_type=NoteType.CREDIT,
            amount=Decimal("200.00"),
            reason="Goodwill credit",
            user=self.user,
        )
        assert note.status == NoteStatus.DRAFT
        assert note.total_amount == Decimal("210.00")

        # Submit note (auto-approves)
        submit_note(note.id, user=self.user)
        note.refresh_from_db()
        assert note.status == NoteStatus.APPROVED

        # Balance reduced from 1050 to 840 (1050 - 210)
        assert get_invoice_balance(invoice.id) == Decimal("840.00")

    def test_trip_financial_close_guard(self):
        """Financial close refused until the job is invoiced."""
        job = JobFactory(
            company=self.company,
            branch=self.branch,
            customer=self.customer,
            status=JobStatus.TRIP_CLOSED,
        )
        JobChargeFactory(job=job, quantity=Decimal("1.00"), rate=Decimal("500.00"))
        trip = TripFactory(
            job=job,
            company=self.company,
            branch=self.branch,
            status=TripStatus.VERIFIED,
        )

        # Attempt to financially close trip while job is 'trip_closed' -> blocked!
        with pytest.raises(BusinessRuleViolation, match="linked job .* is not invoiced"):
            transition_trip_status(trip, TripStatus.FINANCIALLY_CLOSED, user=self.user)

        # Now invoice and approve the job
        invoice = create_invoice_from_jobs(
            customer=self.customer,
            job_ids=[job.id],
            invoice_date=datetime.date(2026, 3, 1),
            user=self.user,
        )
        submit_invoice(invoice.id, user=self.user)
        job.refresh_from_db()
        assert job.status == JobStatus.INVOICED

        # Now financial close succeeds!
        closed_trip = transition_trip_status(trip, TripStatus.FINANCIALLY_CLOSED, user=self.user)
        assert closed_trip.status == TripStatus.FINANCIALLY_CLOSED

    def test_closed_financial_period_refusal(self):
        """Closed financial period refuses invoice creation and submit."""
        FinancialPeriod.objects.create(
            company=self.company,
            fiscal_year=2026,
            period_no=2,
            start_date=datetime.date(2026, 2, 1),
            end_date=datetime.date(2026, 2, 28),
            status="closed",
        )

        job = JobFactory(
            company=self.company,
            branch=self.branch,
            customer=self.customer,
            status=JobStatus.TRIP_CLOSED,
        )
        JobChargeFactory(job=job, quantity=Decimal("1.00"), rate=Decimal("300.00"))

        # Refuses creation with date in closed period
        with pytest.raises(BusinessRuleViolation, match="Action refused: financial period"):
            create_invoice_from_jobs(
                customer=self.customer,
                job_ids=[job.id],
                invoice_date=datetime.date(2026, 2, 15),
                user=self.user,
            )

    def test_cancel_invoice_releases_charges(self):
        """Cancelling a draft invoice releases its charges to be billed on another invoice."""
        job = JobFactory(
            company=self.company,
            branch=self.branch,
            customer=self.customer,
            status=JobStatus.TRIP_CLOSED,
        )
        JobChargeFactory(job=job, quantity=Decimal("1.00"), rate=Decimal("300.00"))

        inv1 = create_invoice_from_jobs(
            customer=self.customer,
            job_ids=[job.id],
            invoice_date=datetime.date(2026, 3, 1),
            user=self.user,
        )
        assert inv1.status == InvoiceStatus.DRAFT

        cancel_invoice(inv1.id, user=self.user)
        inv1.refresh_from_db()
        assert inv1.status == InvoiceStatus.CANCELLED

        # Now the job charge can be billed again
        inv2 = create_invoice_from_jobs(
            customer=self.customer,
            job_ids=[job.id],
            invoice_date=datetime.date(2026, 3, 5),
            user=self.user,
        )
        assert inv2.status == InvoiceStatus.DRAFT

    def test_manual_line_and_discount(self):
        """create_blank_invoice, add_invoice_line, and set_line_discount."""
        invoice = create_blank_invoice(
            customer=self.customer,
            branch=self.branch,
            billing_basis=BillingBasis.JOB,
            invoice_date=datetime.date(2026, 3, 1),
            user=self.user,
        )
        assert invoice.subtotal == Decimal("0.00")

        line = add_invoice_line(
            invoice_id=invoice.id,
            description="Demurrage charges",
            quantity=Decimal("2.00"),
            rate=Decimal("200.00"),
            other_charge_label="Demurrage charges",
            tax_code=self.tax_code,
            user=self.user,
        )
        invoice.refresh_from_db()
        assert invoice.subtotal == Decimal("400.00")
        assert invoice.tax_amount == Decimal("20.00")  # 5% of 400
        assert invoice.total_amount == Decimal("420.00")

        # Set discount 100 on the line
        set_line_discount(line.id, discount_amount=Decimal("100.00"), user=self.user)
        invoice.refresh_from_db()
        assert invoice.subtotal == Decimal("400.00")
        assert invoice.discount_amount == Decimal("100.00")
        # taxable base = 400 - 100 = 300; 5% of 300 = 15.00
        assert invoice.tax_amount == Decimal("15.00")
        # total = 400 - 100 + 15 = 315.00
        assert invoice.total_amount == Decimal("315.00")

    def test_internal_posting_hooks(self):
        """Test internal mark_invoice_posted and mark_note_posted hooks for Stage 8 Finance."""
        invoice = create_blank_invoice(
            customer=self.customer,
            branch=self.branch,
            billing_basis=BillingBasis.JOB,
            invoice_date=datetime.date(2026, 3, 1),
            user=self.user,
        )
        add_invoice_line(
            invoice_id=invoice.id,
            description="Posting test line",
            quantity=Decimal("1.00"),
            rate=Decimal("200.00"),
            other_charge_label="Posting test line",
            user=self.user,
        )
        invoice.refresh_from_db()
        invoice.status = InvoiceStatus.APPROVED
        invoice.save(update_fields=["status"])
        invoice.refresh_from_db()

        posted_inv = mark_invoice_posted(invoice.id, user=self.user)
        assert posted_inv.status == InvoiceStatus.POSTED

        # Note posting
        note = create_note(
            invoice_id=posted_inv.id,
            note_type=NoteType.CREDIT,
            amount=Decimal("50.00"),
            reason="Posting test",
            user=self.user,
        )
        note.status = NoteStatus.APPROVED
        note.save()

        posted_note = mark_note_posted(note.id, user=self.user)
        assert posted_note.status == NoteStatus.POSTED

    def test_set_line_discount_validations(self):
        """Discount cannot exceed line amount and cannot discount non-draft invoice."""
        invoice = create_blank_invoice(
            customer=self.customer,
            branch=self.branch,
            billing_basis=BillingBasis.JOB,
            invoice_date=datetime.date(2026, 3, 1),
            user=self.user,
        )
        line = add_invoice_line(
            invoice_id=invoice.id,
            description="Demurrage charges",
            quantity=Decimal("1.00"),
            rate=Decimal("100.00"),
            other_charge_label="Demurrage charges",
            user=self.user,
        )
        from core.exceptions import BusinessRuleViolation

        with pytest.raises(BusinessRuleViolation, match="exceed line amount"):
            set_line_discount(line.id, discount_amount=Decimal("150.00"), user=self.user)

        invoice.status = InvoiceStatus.APPROVED
        invoice.save()
        with pytest.raises(BusinessRuleViolation, match="only draft allowed"):
            set_line_discount(line.id, discount_amount=Decimal("50.00"), user=self.user)
