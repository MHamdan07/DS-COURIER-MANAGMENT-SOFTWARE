import uuid
from django.db import models
from core.models import BaseModel


class PostingEventType(models.TextChoices):
    INVOICE_REVENUE = "invoice_revenue", "Invoice Revenue"
    INVOICE_TAX = "invoice_tax", "Invoice Tax"
    CREDIT_NOTE_REVENUE = "credit_note_revenue", "Credit Note Revenue"
    CREDIT_NOTE_TAX = "credit_note_tax", "Credit Note Tax"
    DEBIT_NOTE_REVENUE = "debit_note_revenue", "Debit Note Revenue"
    DEBIT_NOTE_TAX = "debit_note_tax", "Debit Note Tax"
    EXPENSE = "expense", "Expense"
    FUEL = "fuel", "Fuel"
    DRIVER_ADVANCE = "driver_advance", "Driver Advance"
    INCENTIVE = "incentive", "Incentive"
    MAINTENANCE_EXTERNAL = "maintenance_external", "Maintenance External"
    STOCK_RECEIPT = "stock_receipt", "Stock Receipt"
    STOCK_ISSUE = "stock_issue", "Stock Issue"
    STOCK_RETURN = "stock_return", "Stock Return"
    STOCK_ADJUSTMENT = "stock_adjustment", "Stock Adjustment"
    STOCK_SCRAP = "stock_scrap", "Stock Scrap"
    DEPRECIATION = "depreciation", "Depreciation"


class PostingChargeType(models.TextChoices):
    FREIGHT = "freight", "Freight"
    PARKING = "parking", "Parking"
    RENTAL = "rental", "Rental"
    OTHER = "other", "Other"


class PostingRuleStatus(models.TextChoices):
    ACTIVE = "active", "Active"
    INACTIVE = "inactive", "Inactive"


class PostingRule(BaseModel):
    company = models.ForeignKey(
        "platform.Company",
        on_delete=models.RESTRICT,
        db_column="company_id",
        related_name="posting_rules",
    )
    event_type = models.CharField(
        max_length=50,
        choices=PostingEventType.choices,
    )
    expense_category = models.ForeignKey(
        "costs.ExpenseCategory",
        on_delete=models.RESTRICT,
        null=True,
        blank=True,
        db_column="expense_category_id",
        related_name="posting_rules",
    )
    charge_type = models.CharField(
        max_length=20,
        null=True,
        blank=True,
        choices=PostingChargeType.choices,
    )
    debit_gl_account = models.ForeignKey(
        "finance.GLAccount",
        on_delete=models.RESTRICT,
        db_column="debit_gl_account_id",
        related_name="debit_posting_rules",
    )
    credit_gl_account = models.ForeignKey(
        "finance.GLAccount",
        on_delete=models.RESTRICT,
        db_column="credit_gl_account_id",
        related_name="credit_posting_rules",
    )
    status = models.CharField(
        max_length=20,
        choices=PostingRuleStatus.choices,
        default=PostingRuleStatus.ACTIVE,
    )

    class Meta:
        db_table = "posting_rules"
        ordering = ["event_type", "charge_type"]
        indexes = [
            models.Index(fields=["company_id"], name="idx_posting_rules_company_id"),
            models.Index(fields=["event_type"], name="idx_posting_rules_event_type"),
            models.Index(fields=["expense_category_id"], name="idx_posting_rules_expense_cat"),
            models.Index(fields=["charge_type"], name="idx_posting_rules_charge_type"),
            models.Index(fields=["debit_gl_account_id"], name="idx_posting_rules_debit_acc"),
            models.Index(fields=["credit_gl_account_id"], name="idx_posting_rules_credit_acc"),
            models.Index(fields=["status"], name="idx_posting_rules_status"),
        ]
        constraints = [
            models.CheckConstraint(
                condition=~models.Q(debit_gl_account=models.F("credit_gl_account")),
                name="chk_posting_rules_diff_accounts",
            ),
            models.CheckConstraint(
                condition=models.Q(event_type__in=PostingEventType.values),
                name="chk_posting_rules_event_type",
            ),
            models.CheckConstraint(
                condition=models.Q(charge_type__isnull=True) | models.Q(charge_type__in=PostingChargeType.values),
                name="chk_posting_rules_charge_type",
            ),
            models.CheckConstraint(
                condition=models.Q(status__in=PostingRuleStatus.values),
                name="chk_posting_rules_status",
            ),
            models.UniqueConstraint(
                fields=["company", "event_type", "expense_category", "charge_type"],
                condition=models.Q(status="active"),
                nulls_distinct=False,
                name="uq_posting_rules_active",
            ),
        ]

    def __str__(self):
        desc = f"{self.event_type}"
        if self.charge_type:
            desc += f" ({self.charge_type})"
        if self.expense_category_id:
            desc += f" [cat: {self.expense_category_id}]"
        return f"{desc}: Dr {self.debit_gl_account.account_code} / Cr {self.credit_gl_account.account_code}"
