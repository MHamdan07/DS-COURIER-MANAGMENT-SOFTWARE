from decimal import Decimal
import uuid
from django.db import models
from core.models import BaseModel


class FinancialPostingSourceType(models.TextChoices):
    INVOICE = "invoice", "Invoice"
    CREDIT_NOTE = "credit_note", "Credit Note"
    DEBIT_NOTE = "debit_note", "Debit Note"
    EXPENSE = "expense", "Expense"
    FUEL = "fuel", "Fuel"
    DRIVER_ADVANCE = "driver_advance", "Driver Advance"
    INCENTIVE = "incentive", "Incentive"
    MAINTENANCE_JOB = "maintenance_job", "Maintenance Job"
    STOCK_MOVEMENT = "stock_movement", "Stock Movement"
    DEPRECIATION_ENTRY = "depreciation_entry", "Depreciation Entry"


class FinancialPostingStatus(models.TextChoices):
    PENDING = "pending", "Pending"
    SENT = "sent", "Sent"
    ACCEPTED = "accepted", "Accepted"
    FAILED = "failed", "Failed"


class FinancialPosting(BaseModel):
    company = models.ForeignKey(
        "platform.Company",
        on_delete=models.RESTRICT,
        db_column="company_id",
        related_name="financial_postings",
    )
    posting_no = models.CharField(max_length=100)
    source_type = models.CharField(
        max_length=30,
        choices=FinancialPostingSourceType.choices,
    )
    source_id = models.UUIDField()
    financial_period = models.ForeignKey(
        "platform.FinancialPeriod",
        on_delete=models.RESTRICT,
        null=True,
        blank=True,
        db_column="financial_period_id",
        related_name="financial_postings",
    )
    posting_date = models.DateField()
    currency = models.ForeignKey(
        "platform.Currency",
        on_delete=models.RESTRICT,
        db_column="currency_id",
        related_name="financial_postings",
    )
    total_debit = models.DecimalField(
        max_digits=18,
        decimal_places=2,
        default=Decimal("0.00"),
    )
    total_credit = models.DecimalField(
        max_digits=18,
        decimal_places=2,
        default=Decimal("0.00"),
    )
    status = models.CharField(
        max_length=20,
        choices=FinancialPostingStatus.choices,
        default=FinancialPostingStatus.PENDING,
    )
    oracle_batch_ref = models.CharField(max_length=100, null=True, blank=True)
    sent_at = models.DateTimeField(null=True, blank=True)
    error_message = models.TextField(null=True, blank=True)

    class Meta:
        db_table = "financial_postings"
        ordering = ["-posting_date", "-created_at"]
        indexes = [
            models.Index(fields=["company_id"], name="idx_fin_post_company_id"),
            models.Index(fields=["financial_period_id"], name="idx_fin_post_period_id"),
            models.Index(fields=["currency_id"], name="idx_fin_post_currency_id"),
            models.Index(fields=["status"], name="idx_fin_post_status"),
            models.Index(fields=["posting_date"], name="idx_fin_post_posting_date"),
            models.Index(fields=["source_type", "source_id"], name="idx_fin_post_source"),
        ]
        constraints = [
            models.UniqueConstraint(
                fields=["company", "posting_no"],
                name="uq_financial_postings_no",
            ),
            models.UniqueConstraint(
                fields=["source_type", "source_id"],
                name="uq_financial_postings_source",
            ),
            models.CheckConstraint(
                condition=models.Q(source_type__in=FinancialPostingSourceType.values),
                name="chk_financial_postings_source_type",
            ),
            models.CheckConstraint(
                condition=models.Q(status__in=FinancialPostingStatus.values),
                name="chk_financial_postings_status",
            ),
            models.CheckConstraint(
                condition=models.Q(status="failed") | models.Q(total_debit=models.F("total_credit")),
                name="chk_financial_postings_balance",
            ),
        ]

    def __str__(self):
        return f"{self.posting_no} ({self.source_type}:{self.source_id}) - {self.status}"


class FinancialPostingLine(BaseModel):
    financial_posting = models.ForeignKey(
        FinancialPosting,
        on_delete=models.CASCADE,
        db_column="financial_posting_id",
        related_name="lines",
    )
    gl_account = models.ForeignKey(
        "finance.GLAccount",
        on_delete=models.RESTRICT,
        db_column="gl_account_id",
        related_name="posting_lines",
    )
    cost_centre = models.ForeignKey(
        "platform.CostCentre",
        on_delete=models.RESTRICT,
        null=True,
        blank=True,
        db_column="cost_centre_id",
        related_name="posting_lines",
    )
    vehicle = models.ForeignKey(
        "masterdata.Vehicle",
        on_delete=models.RESTRICT,
        null=True,
        blank=True,
        db_column="vehicle_id",
        related_name="posting_lines",
    )
    customer = models.ForeignKey(
        "masterdata.Customer",
        on_delete=models.RESTRICT,
        null=True,
        blank=True,
        db_column="customer_id",
        related_name="posting_lines",
    )
    vendor = models.ForeignKey(
        "masterdata.Vendor",
        on_delete=models.RESTRICT,
        null=True,
        blank=True,
        db_column="vendor_id",
        related_name="posting_lines",
    )
    debit = models.DecimalField(
        max_digits=18,
        decimal_places=2,
        default=Decimal("0.00"),
    )
    credit = models.DecimalField(
        max_digits=18,
        decimal_places=2,
        default=Decimal("0.00"),
    )
    description = models.TextField(null=True, blank=True)

    class Meta:
        db_table = "financial_posting_lines"
        ordering = ["created_at"]
        indexes = [
            models.Index(fields=["financial_posting_id"], name="idx_posting_lines_post_id"),
            models.Index(fields=["gl_account_id"], name="idx_posting_lines_acc_id"),
            models.Index(fields=["cost_centre_id"], name="idx_posting_lines_cc_id"),
            models.Index(fields=["vehicle_id"], name="idx_posting_lines_veh_id"),
            models.Index(fields=["customer_id"], name="idx_posting_lines_cust_id"),
            models.Index(fields=["vendor_id"], name="idx_posting_lines_ven_id"),
        ]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(debit__gte=Decimal("0.00")),
                name="chk_posting_lines_debit_nonneg",
            ),
            models.CheckConstraint(
                condition=models.Q(credit__gte=Decimal("0.00")),
                name="chk_posting_lines_credit_nonneg",
            ),
            models.CheckConstraint(
                condition=(
                    models.Q(debit__gt=Decimal("0.00"), credit=Decimal("0.00"))
                    | models.Q(credit__gt=Decimal("0.00"), debit=Decimal("0.00"))
                ),
                name="chk_posting_lines_debit_credit",
            ),
        ]

    def __str__(self):
        return f"{self.financial_posting.posting_no} - {self.gl_account.account_code}: Dr {self.debit} / Cr {self.credit}"
