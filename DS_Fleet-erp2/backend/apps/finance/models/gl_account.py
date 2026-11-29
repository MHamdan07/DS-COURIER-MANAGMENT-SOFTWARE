import uuid
from django.db import models
from core.models import BaseModel


class GLAccountType(models.TextChoices):
    REVENUE = "revenue", "Revenue"
    EXPENSE = "expense", "Expense"
    ASSET = "asset", "Asset"
    LIABILITY = "liability", "Liability"
    EQUITY = "equity", "Equity"


class GLAccountStatus(models.TextChoices):
    ACTIVE = "active", "Active"
    INACTIVE = "inactive", "Inactive"


class GLAccount(BaseModel):
    company = models.ForeignKey(
        "platform.Company",
        on_delete=models.RESTRICT,
        db_column="company_id",
        related_name="gl_accounts",
    )
    account_code = models.CharField(max_length=50)
    name = models.CharField(max_length=255)
    account_type = models.CharField(
        max_length=20,
        choices=GLAccountType.choices,
    )
    oracle_ref = models.CharField(max_length=100, null=True, blank=True)
    status = models.CharField(
        max_length=20,
        choices=GLAccountStatus.choices,
        default=GLAccountStatus.ACTIVE,
    )

    class Meta:
        db_table = "gl_accounts"
        ordering = ["account_code"]
        indexes = [
            models.Index(fields=["company_id"], name="idx_gl_accounts_company_id"),
            models.Index(fields=["account_type"], name="idx_gl_accounts_type"),
            models.Index(fields=["status"], name="idx_gl_accounts_status"),
            models.Index(fields=["oracle_ref"], name="idx_gl_accounts_oracle_ref"),
        ]
        constraints = [
            models.UniqueConstraint(
                fields=["company", "account_code"],
                name="uq_gl_accounts_code",
            ),
            models.CheckConstraint(
                condition=models.Q(account_type__in=GLAccountType.values),
                name="chk_gl_accounts_type",
            ),
            models.CheckConstraint(
                condition=models.Q(status__in=GLAccountStatus.values),
                name="chk_gl_accounts_status",
            ),
        ]

    def __str__(self):
        return f"{self.account_code} - {self.name}"
