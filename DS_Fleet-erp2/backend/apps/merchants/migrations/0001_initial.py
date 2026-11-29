import uuid
import django.db.models.deletion
from django.db import migrations, models
import apps.merchants.models.profile


class Migration(migrations.Migration):

    initial = True

    dependencies = [
        ("masterdata", "0001_initial"),
        ("platform", "0025_courier_roles_and_sequences"),
    ]

    operations = [
        migrations.CreateModel(
            name="MerchantProfile",
            fields=[
                ("id", models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("created_by", models.UUIDField(blank=True, null=True)),
                ("updated_by", models.UUIDField(blank=True, null=True)),
                ("deleted_at", models.DateTimeField(blank=True, db_index=True, null=True)),
                ("brand_name", models.CharField(max_length=150)),
                (
                    "api_key",
                    models.CharField(
                        db_index=True,
                        default=apps.merchants.models.profile.generate_merchant_api_key,
                        help_text="Secret key for Shopify/WooCommerce store integration",
                        max_length=100,
                        unique=True,
                    ),
                ),
                ("webhook_url", models.URLField(blank=True, help_text="Endpoint for delivery notifications", null=True)),
                ("bank_name", models.CharField(blank=True, max_length=100, null=True)),
                ("bank_account_title", models.CharField(blank=True, max_length=150, null=True)),
                ("bank_account_number", models.CharField(blank=True, max_length=50, null=True)),
                ("bank_iban", models.CharField(blank=True, max_length=50, null=True)),
                (
                    "payout_frequency",
                    models.CharField(
                        choices=[("daily", "Daily"), ("twice_weekly", "Twice a Week"), ("weekly", "Weekly")],
                        default="weekly",
                        max_length=20,
                    ),
                ),
                ("is_active", models.BooleanField(default=True)),
                (
                    "company",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.RESTRICT,
                        related_name="merchants",
                        to="platform.company",
                    ),
                ),
                (
                    "customer",
                    models.OneToOneField(
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="merchant_profile",
                        to="masterdata.customer",
                    ),
                ),
                (
                    "default_origin_branch",
                    models.ForeignKey(
                        blank=True,
                        null=True,
                        on_delete=django.db.models.deletion.RESTRICT,
                        related_name="default_merchants",
                        to="platform.branch",
                    ),
                ),
                (
                    "user",
                    models.ForeignKey(
                        blank=True,
                        null=True,
                        on_delete=django.db.models.deletion.SET_NULL,
                        related_name="merchants",
                        to="platform.user",
                    ),
                ),
            ],
            options={
                "db_table": "merchant_profiles",
            },
        ),
    ]
