import secrets
from django.db import models
from core.models import SoftDeleteModel
from apps.platform.models import Company, Branch, User
from apps.masterdata.models import Customer


def generate_merchant_api_key():
    return f"mrk_live_{secrets.token_hex(20)}"


class PayoutFrequency(models.TextChoices):
    DAILY = "daily", "Daily"
    TWICE_WEEKLY = "twice_weekly", "Twice a Week"
    WEEKLY = "weekly", "Weekly"


class MerchantProfile(SoftDeleteModel):
    company = models.ForeignKey(Company, on_delete=models.RESTRICT, related_name="merchants")
    customer = models.OneToOneField(Customer, on_delete=models.CASCADE, related_name="merchant_profile")
    user = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True, related_name="merchants")
    
    brand_name = models.CharField(max_length=150)
    api_key = models.CharField(
        max_length=100,
        unique=True,
        default=generate_merchant_api_key,
        db_index=True,
        help_text="Secret key for Shopify/WooCommerce store integration",
    )
    webhook_url = models.URLField(null=True, blank=True, help_text="Endpoint for delivery notifications")
    default_origin_branch = models.ForeignKey(
        Branch,
        on_delete=models.RESTRICT,
        null=True,
        blank=True,
        related_name="default_merchants",
    )
    
    # Bank & COD Remittance details
    bank_name = models.CharField(max_length=100, null=True, blank=True)
    bank_account_title = models.CharField(max_length=150, null=True, blank=True)
    bank_account_number = models.CharField(max_length=50, null=True, blank=True)
    bank_iban = models.CharField(max_length=50, null=True, blank=True)
    payout_frequency = models.CharField(
        max_length=20, choices=PayoutFrequency.choices, default=PayoutFrequency.WEEKLY
    )
    
    is_active = models.BooleanField(default=True)

    class Meta:
        db_table = "merchant_profiles"

    def __str__(self):
        return f"{self.brand_name} ({self.customer.name})"

    def rotate_api_key(self):
        self.api_key = generate_merchant_api_key()
        self.save(update_fields=["api_key", "updated_at"])
        return self.api_key
