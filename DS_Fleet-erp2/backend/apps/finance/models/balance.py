from decimal import Decimal
from django.db import models
from core.models import BaseModel


class ARBalance(BaseModel):
    customer = models.OneToOneField(
        "masterdata.Customer",
        on_delete=models.RESTRICT,
        db_column="customer_id",
        related_name="ar_balance",
    )
    balance_amount = models.DecimalField(
        max_digits=18,
        decimal_places=2,
    )
    overdue_amount = models.DecimalField(
        max_digits=18,
        decimal_places=2,
        default=Decimal("0.00"),
    )
    as_of = models.DateTimeField()

    class Meta:
        db_table = "ar_balances"
        ordering = ["-as_of"]
        indexes = [
            models.Index(fields=["as_of"], name="idx_ar_balances_as_of"),
        ]

    def __str__(self):
        return f"AR {self.customer.customer_code}: {self.balance_amount} (as of {self.as_of})"


class APBalance(BaseModel):
    vendor = models.OneToOneField(
        "masterdata.Vendor",
        on_delete=models.RESTRICT,
        db_column="vendor_id",
        related_name="ap_balance",
    )
    balance_amount = models.DecimalField(
        max_digits=18,
        decimal_places=2,
    )
    as_of = models.DateTimeField()

    class Meta:
        db_table = "ap_balances"
        ordering = ["-as_of"]
        indexes = [
            models.Index(fields=["as_of"], name="idx_ap_balances_as_of"),
        ]

    def __str__(self):
        return f"AP {self.vendor.vendor_code}: {self.balance_amount} (as of {self.as_of})"
