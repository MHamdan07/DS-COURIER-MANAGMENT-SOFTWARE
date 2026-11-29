from decimal import Decimal
import uuid
from django.db import models
from django.db.models import F, Q


class NoteType(models.TextChoices):
    CREDIT = "credit", "Credit"
    DEBIT = "debit", "Debit"


class NoteStatus(models.TextChoices):
    DRAFT = "draft", "Draft"
    PENDING_APPROVAL = "pending_approval", "Pending Approval"
    APPROVED = "approved", "Approved"
    POSTED = "posted", "Posted"
    CANCELLED = "cancelled", "Cancelled"


class CreditDebitNote(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    company = models.ForeignKey(
        "platform.Company",
        on_delete=models.RESTRICT,
        db_column="company_id",
        related_name="credit_debit_notes",
    )
    note_no = models.CharField(max_length=100)
    note_type = models.CharField(
        max_length=10,
        choices=NoteType.choices,
    )
    invoice = models.ForeignKey(
        "billing.Invoice",
        on_delete=models.RESTRICT,
        db_column="invoice_id",
        related_name="credit_debit_notes",
    )
    customer = models.ForeignKey(
        "masterdata.Customer",
        on_delete=models.RESTRICT,
        db_column="customer_id",
        related_name="credit_debit_notes",
    )
    reason = models.TextField()
    amount = models.DecimalField(
        max_digits=18,
        decimal_places=2,
    )
    tax_amount = models.DecimalField(
        max_digits=18,
        decimal_places=2,
        default=Decimal("0.00"),
    )
    total_amount = models.GeneratedField(
        expression=F("amount") + F("tax_amount"),
        output_field=models.DecimalField(max_digits=18, decimal_places=2),
        db_persist=True,
    )
    status = models.CharField(
        max_length=20,
        choices=NoteStatus.choices,
        default=NoteStatus.DRAFT,
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    created_by = models.ForeignKey(
        "platform.User",
        on_delete=models.RESTRICT,
        null=True,
        blank=True,
        db_column="created_by",
        related_name="credit_debit_notes_created",
    )
    updated_by = models.ForeignKey(
        "platform.User",
        on_delete=models.RESTRICT,
        null=True,
        blank=True,
        db_column="updated_by",
        related_name="credit_debit_notes_updated",
    )

    class Meta:
        db_table = "credit_debit_notes"
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["company_id"], name="idx_notes_company_id"),
            models.Index(fields=["invoice_id"], name="idx_notes_invoice_id"),
            models.Index(fields=["customer_id"], name="idx_notes_customer_id"),
            models.Index(fields=["status"], name="idx_notes_status"),
            models.Index(fields=["created_by"], name="idx_notes_created_by"),
            models.Index(fields=["updated_by"], name="idx_notes_updated_by"),
        ]
        constraints = [
            models.UniqueConstraint(
                fields=["company", "note_no"],
                name="uq_credit_debit_notes_company_no",
            ),
            models.CheckConstraint(
                condition=Q(amount__gt=0),
                name="chk_notes_amount_gt_zero",
            ),
            models.CheckConstraint(
                condition=Q(tax_amount__gte=0),
                name="chk_notes_tax_non_neg",
            ),
        ]

    def __str__(self):
        return f"{self.note_no} ({self.note_type} - {self.status})"
