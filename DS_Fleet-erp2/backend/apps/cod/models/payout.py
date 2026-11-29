from decimal import Decimal
from django.db import models
from core.models import SoftDeleteModel
from apps.platform.models import Branch, Company, User
from apps.masterdata.models import Customer
from apps.courier.models import Parcel
from apps.lastmile.models import DeliveryRunsheet


class PayoutStatus(models.TextChoices):
    DRAFT = "draft", "Draft"
    APPROVED = "approved", "Approved"
    PAID = "paid", "Paid / Remitted"


class RiderCashSettlement(SoftDeleteModel):
    company = models.ForeignKey(Company, on_delete=models.RESTRICT)
    branch = models.ForeignKey(Branch, on_delete=models.RESTRICT, related_name="cash_settlements")
    runsheet = models.OneToOneField(DeliveryRunsheet, on_delete=models.RESTRICT, related_name="cash_settlement")
    cashier = models.ForeignKey(User, on_delete=models.RESTRICT, related_name="settled_runsheets")

    expected_cash = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal("0.00"))
    received_cash = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal("0.00"))
    shortage_amount = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal("0.00"))
    settled_at = models.DateTimeField(auto_now_add=True)
    notes = models.TextField(null=True, blank=True)

    class Meta:
        db_table = "courier_rider_cash_settlements"

    def __str__(self):
        return f"Settlement {self.runsheet.runsheet_no} - Rec: {self.received_cash}"


class MerchantPayout(SoftDeleteModel):
    company = models.ForeignKey(Company, on_delete=models.RESTRICT)
    merchant = models.ForeignKey(Customer, on_delete=models.RESTRICT, related_name="cod_payouts")
    payout_no = models.CharField(max_length=50, unique=True, db_index=True)

    gross_cod_amount = models.DecimalField(max_digits=14, decimal_places=2, default=Decimal("0.00"))
    total_freight_charges = models.DecimalField(max_digits=14, decimal_places=2, default=Decimal("0.00"))
    total_cod_fees = models.DecimalField(max_digits=14, decimal_places=2, default=Decimal("0.00"))
    total_return_charges = models.DecimalField(max_digits=14, decimal_places=2, default=Decimal("0.00"))
    net_payable_amount = models.DecimalField(max_digits=14, decimal_places=2, default=Decimal("0.00"))

    parcel_count = models.PositiveIntegerField(default=0)
    status = models.CharField(max_length=20, choices=PayoutStatus.choices, default=PayoutStatus.PAID, db_index=True)
    bank_reference = models.CharField(max_length=100, null=True, blank=True)
    paid_at = models.DateTimeField(null=True, blank=True)
    financial_posting_id = models.UUIDField(null=True, blank=True)
    created_by = models.ForeignKey(User, on_delete=models.RESTRICT, null=True, blank=True, related_name="created_payouts")

    class Meta:
        db_table = "courier_merchant_payouts"
        indexes = [
            models.Index(fields=["merchant", "status"]),
        ]

    def __str__(self):
        return f"{self.payout_no} - {self.merchant.name} (PKR {self.net_payable_amount})"


class MerchantPayoutItem(SoftDeleteModel):
    payout = models.ForeignKey(MerchantPayout, on_delete=models.CASCADE, related_name="items")
    parcel = models.ForeignKey(Parcel, on_delete=models.RESTRICT, related_name="payout_items")
    cod_amount = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal("0.00"))
    freight_charge = models.DecimalField(max_digits=10, decimal_places=2, default=Decimal("0.00"))
    cod_fee = models.DecimalField(max_digits=10, decimal_places=2, default=Decimal("0.00"))
    return_charge = models.DecimalField(max_digits=10, decimal_places=2, default=Decimal("0.00"))
    net_amount = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal("0.00"))

    class Meta:
        db_table = "courier_merchant_payout_items"
        constraints = [
            models.UniqueConstraint(fields=["payout", "parcel"], name="uq_payout_parcel")
        ]
