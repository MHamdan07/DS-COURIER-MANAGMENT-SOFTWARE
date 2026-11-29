import datetime
from decimal import Decimal
import uuid
from django.contrib.postgres.constraints import ExclusionConstraint
from django.contrib.postgres.fields import RangeOperators
from django.db import models
from django.db.models import F, Func, Q, Value
from django.db.models.functions import Round


class BillingBasis(models.TextChoices):
    JOB = "job", "Job"
    TRIP = "trip", "Trip"
    MONTHLY_RENTAL = "monthly_rental", "Monthly Rental"


class InvoiceStatus(models.TextChoices):
    DRAFT = "draft", "Draft"
    PENDING_APPROVAL = "pending_approval", "Pending Approval"
    APPROVED = "approved", "Approved"
    POSTED = "posted", "Posted"
    CANCELLED = "cancelled", "Cancelled"


class ChargeType(models.TextChoices):
    FREIGHT = "freight", "Freight"
    PARKING = "parking", "Parking"
    RENTAL = "rental", "Rental"
    OTHER = "other", "Other"


class Invoice(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    company = models.ForeignKey(
        "platform.Company",
        on_delete=models.RESTRICT,
        db_column="company_id",
        related_name="invoices",
    )
    branch = models.ForeignKey(
        "platform.Branch",
        on_delete=models.RESTRICT,
        db_column="branch_id",
        related_name="invoices",
    )
    invoice_no = models.CharField(max_length=100)
    customer = models.ForeignKey(
        "masterdata.Customer",
        on_delete=models.RESTRICT,
        db_column="customer_id",
        related_name="invoices",
    )
    contract = models.ForeignKey(
        "masterdata.Contract",
        on_delete=models.RESTRICT,
        null=True,
        blank=True,
        db_column="contract_id",
        related_name="invoices",
    )
    billing_basis = models.CharField(
        max_length=20,
        choices=BillingBasis.choices,
    )
    customer_po_reference = models.CharField(
        max_length=100,
        null=True,
        blank=True,
    )
    invoice_date = models.DateField(default=datetime.date.today)
    due_date = models.DateField()
    period_from = models.DateField(null=True, blank=True)
    period_to = models.DateField(null=True, blank=True)
    currency = models.ForeignKey(
        "platform.Currency",
        on_delete=models.RESTRICT,
        db_column="currency_id",
        related_name="invoices",
    )
    subtotal = models.DecimalField(
        max_digits=18,
        decimal_places=2,
        default=Decimal("0.00"),
    )
    discount_amount = models.DecimalField(
        max_digits=18,
        decimal_places=2,
        default=Decimal("0.00"),
    )
    tax_amount = models.DecimalField(
        max_digits=18,
        decimal_places=2,
        default=Decimal("0.00"),
    )
    total_amount = models.GeneratedField(
        expression=F("subtotal") - F("discount_amount") + F("tax_amount"),
        output_field=models.DecimalField(max_digits=18, decimal_places=2),
        db_persist=True,
    )
    status = models.CharField(
        max_length=20,
        choices=InvoiceStatus.choices,
        default=InvoiceStatus.DRAFT,
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    created_by = models.ForeignKey(
        "platform.User",
        on_delete=models.RESTRICT,
        null=True,
        blank=True,
        db_column="created_by",
        related_name="invoices_created",
    )
    updated_by = models.ForeignKey(
        "platform.User",
        on_delete=models.RESTRICT,
        null=True,
        blank=True,
        db_column="updated_by",
        related_name="invoices_updated",
    )

    class Meta:
        db_table = "invoices"
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["company_id"], name="idx_invoices_company_id"),
            models.Index(fields=["branch_id"], name="idx_invoices_branch_id"),
            models.Index(fields=["customer_id"], name="idx_invoices_customer_id"),
            models.Index(fields=["contract_id"], name="idx_invoices_contract_id"),
            models.Index(fields=["currency_id"], name="idx_invoices_currency_id"),
            models.Index(fields=["status"], name="idx_invoices_status"),
            models.Index(fields=["invoice_date"], name="idx_invoices_invoice_date"),
            models.Index(fields=["created_by"], name="idx_invoices_created_by"),
            models.Index(fields=["updated_by"], name="idx_invoices_updated_by"),
        ]
        constraints = [
            models.UniqueConstraint(
                fields=["company", "invoice_no"],
                name="uq_invoices_company_no",
            ),
            models.CheckConstraint(
                condition=Q(due_date__gte=F("invoice_date")),
                name="chk_invoices_due_date",
            ),
            models.CheckConstraint(
                condition=~Q(billing_basis=BillingBasis.MONTHLY_RENTAL)
                | (
                    Q(period_from__isnull=False)
                    & Q(period_to__isnull=False)
                    & Q(period_to__gte=F("period_from"))
                ),
                name="chk_invoices_rental_periods",
            ),
            ExclusionConstraint(
                name="uq_invoices_rental_period",
                expressions=[
                    ("contract", RangeOperators.EQUAL),
                    (
                        Func(
                            F("period_from"),
                            F("period_to"),
                            Value("[]"),
                            function="daterange",
                        ),
                        RangeOperators.OVERLAPS,
                    ),
                ],
                condition=Q(billing_basis="monthly_rental") & ~Q(status="cancelled"),
            ),
        ]

    def __str__(self):
        return f"{self.invoice_no} ({self.status})"


class InvoiceLine(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    invoice = models.ForeignKey(
        Invoice,
        on_delete=models.CASCADE,
        db_column="invoice_id",
        related_name="lines",
    )
    job = models.ForeignKey(
        "operations.Job",
        on_delete=models.RESTRICT,
        null=True,
        blank=True,
        db_column="job_id",
        related_name="invoice_lines",
    )
    trip = models.ForeignKey(
        "operations.Trip",
        on_delete=models.RESTRICT,
        null=True,
        blank=True,
        db_column="trip_id",
        related_name="invoice_lines",
    )
    job_charge = models.ForeignKey(
        "operations.JobCharge",
        on_delete=models.RESTRICT,
        null=True,
        blank=True,
        db_column="job_charge_id",
        related_name="invoice_lines",
    )
    rate_card_line = models.ForeignKey(
        "masterdata.RateCardLine",
        on_delete=models.RESTRICT,
        null=True,
        blank=True,
        db_column="rate_card_line_id",
        related_name="invoice_lines",
    )
    charge_type = models.CharField(
        max_length=20,
        choices=ChargeType.choices,
    )
    other_charge_label = models.CharField(
        max_length=100,
        null=True,
        blank=True,
        help_text="Custom label specified when charge_type is 'other' (e.g. Loading labour, Detention).",
    )
    description = models.TextField()
    quantity = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        default=Decimal("1.00"),
    )
    rate = models.DecimalField(
        max_digits=18,
        decimal_places=2,
    )
    amount = models.GeneratedField(
        expression=Round(F("quantity") * F("rate"), 2),
        output_field=models.DecimalField(max_digits=18, decimal_places=2),
        db_persist=True,
    )
    discount_amount = models.DecimalField(
        max_digits=18,
        decimal_places=2,
        default=Decimal("0.00"),
    )
    tax_code = models.ForeignKey(
        "platform.TaxCode",
        on_delete=models.RESTRICT,
        null=True,
        blank=True,
        db_column="tax_code_id",
        related_name="invoice_lines",
    )
    tax_rate = models.DecimalField(
        max_digits=7,
        decimal_places=4,
        null=True,
        blank=True,
        help_text="Tax rate percentage applied to this line.",
    )
    tax_amount = models.DecimalField(
        max_digits=18,
        decimal_places=2,
        default=Decimal("0.00"),
    )
    line_total = models.GeneratedField(
        expression=Round(F("quantity") * F("rate"), 2) - F("discount_amount") + F("tax_amount"),
        output_field=models.DecimalField(max_digits=18, decimal_places=2),
        db_persist=True,
    )

    @property
    def effective_tax_rate(self) -> Decimal:
        if self.tax_rate is not None:
            return self.tax_rate
        if self.tax_code:
            return self.tax_code.rate_percent
        return Decimal("0.0000")

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    created_by = models.ForeignKey(
        "platform.User",
        on_delete=models.RESTRICT,
        null=True,
        blank=True,
        db_column="created_by",
        related_name="invoice_lines_created",
    )
    updated_by = models.ForeignKey(
        "platform.User",
        on_delete=models.RESTRICT,
        null=True,
        blank=True,
        db_column="updated_by",
        related_name="invoice_lines_updated",
    )

    class Meta:
        db_table = "invoice_lines"
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["invoice_id"], name="idx_invoice_lines_invoice_id"),
            models.Index(fields=["job_id"], name="idx_invoice_lines_job_id"),
            models.Index(fields=["trip_id"], name="idx_invoice_lines_trip_id"),
            models.Index(fields=["job_charge_id"], name="idx_inv_lines_charge_id"),
            models.Index(fields=["rate_card_line_id"], name="idx_inv_lines_rate_line_id"),
            models.Index(fields=["tax_code_id"], name="idx_invoice_lines_tax_id"),
            models.Index(fields=["created_by"], name="idx_invoice_lines_created_by"),
            models.Index(fields=["updated_by"], name="idx_invoice_lines_updated_by"),
        ]
        constraints = [
            models.CheckConstraint(
                condition=Q(quantity__gt=0),
                name="chk_invoice_lines_quantity",
            ),
            models.CheckConstraint(
                condition=Q(rate__gte=0),
                name="chk_invoice_lines_rate",
            ),
            models.CheckConstraint(
                condition=Q(discount_amount__gte=0),
                name="chk_invoice_lines_discount_non_neg",
            ),
            models.CheckConstraint(
                condition=Q(tax_amount__gte=0),
                name="chk_invoice_lines_tax_non_neg",
            ),
            models.CheckConstraint(
                condition=Q(discount_amount__lte=Round(F("quantity") * F("rate"), 2)),
                name="chk_invoice_lines_discount",
            ),
        ]

    def __str__(self):
        return f"{self.invoice.invoice_no} line: {self.description} ({self.charge_type})"
