import uuid
from decimal import Decimal
from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):

    initial = True

    dependencies = [
        ("platform", "0025_courier_roles_and_sequences"),
        ("masterdata", "0001_initial"),
        ("courier", "0001_initial"),
        ("lastmile", "0001_initial"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name="RiderCashSettlement",
            fields=[
                ("id", models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False)),
                ("created_at", models.DateTimeField(auto_now_add=True, db_index=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("is_deleted", models.BooleanField(db_index=True, default=False)),
                ("deleted_at", models.DateTimeField(blank=True, null=True)),
                ("expected_cash", models.DecimalField(decimal_places=2, default=Decimal("0.00"), max_digits=12)),
                ("received_cash", models.DecimalField(decimal_places=2, default=Decimal("0.00"), max_digits=12)),
                ("shortage_amount", models.DecimalField(decimal_places=2, default=Decimal("0.00"), max_digits=12)),
                ("settled_at", models.DateTimeField(auto_now_add=True)),
                ("notes", models.TextField(blank=True, null=True)),
                (
                    "branch",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.RESTRICT,
                        related_name="cash_settlements",
                        to="platform.branch",
                    ),
                ),
                (
                    "cashier",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.RESTRICT,
                        related_name="settled_runsheets",
                        to=settings.AUTH_USER_MODEL,
                    ),
                ),
                (
                    "company",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.RESTRICT,
                        to="platform.company",
                    ),
                ),
                (
                    "deleted_by",
                    models.ForeignKey(
                        blank=True,
                        null=True,
                        on_delete=django.db.models.deletion.SET_NULL,
                        related_name="%(class)s_deleted",
                        to=settings.AUTH_USER_MODEL,
                    ),
                ),
                (
                    "runsheet",
                    models.OneToOneField(
                        on_delete=django.db.models.deletion.RESTRICT,
                        related_name="cash_settlement",
                        to="lastmile.deliveryrunsheet",
                    ),
                ),
            ],
            options={
                "db_table": "courier_rider_cash_settlements",
            },
        ),
        migrations.CreateModel(
            name="MerchantPayout",
            fields=[
                ("id", models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False)),
                ("created_at", models.DateTimeField(auto_now_add=True, db_index=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("is_deleted", models.BooleanField(db_index=True, default=False)),
                ("deleted_at", models.DateTimeField(blank=True, null=True)),
                ("payout_no", models.CharField(db_index=True, max_length=50, unique=True)),
                ("gross_cod_amount", models.DecimalField(decimal_places=2, default=Decimal("0.00"), max_digits=14)),
                ("total_freight_charges", models.DecimalField(decimal_places=2, default=Decimal("0.00"), max_digits=14)),
                ("total_cod_fees", models.DecimalField(decimal_places=2, default=Decimal("0.00"), max_digits=14)),
                ("total_return_charges", models.DecimalField(decimal_places=2, default=Decimal("0.00"), max_digits=14)),
                ("net_payable_amount", models.DecimalField(decimal_places=2, default=Decimal("0.00"), max_digits=14)),
                ("parcel_count", models.PositiveIntegerField(default=0)),
                (
                    "status",
                    models.CharField(
                        choices=[("draft", "Draft"), ("approved", "Approved"), ("paid", "Paid / Remitted")],
                        db_index=True,
                        default="paid",
                        max_length=20,
                    ),
                ),
                ("bank_reference", models.CharField(blank=True, max_length=100, null=True)),
                ("paid_at", models.DateTimeField(blank=True, null=True)),
                ("financial_posting_id", models.UUIDField(blank=True, null=True)),
                (
                    "company",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.RESTRICT,
                        to="platform.company",
                    ),
                ),
                (
                    "created_by",
                    models.ForeignKey(
                        blank=True,
                        null=True,
                        on_delete=django.db.models.deletion.RESTRICT,
                        related_name="created_payouts",
                        to=settings.AUTH_USER_MODEL,
                    ),
                ),
                (
                    "deleted_by",
                    models.ForeignKey(
                        blank=True,
                        null=True,
                        on_delete=django.db.models.deletion.SET_NULL,
                        related_name="%(class)s_deleted",
                        to=settings.AUTH_USER_MODEL,
                    ),
                ),
                (
                    "merchant",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.RESTRICT,
                        related_name="cod_payouts",
                        to="masterdata.customer",
                    ),
                ),
            ],
            options={
                "db_table": "courier_merchant_payouts",
            },
        ),
        migrations.CreateModel(
            name="MerchantPayoutItem",
            fields=[
                ("id", models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False)),
                ("created_at", models.DateTimeField(auto_now_add=True, db_index=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("is_deleted", models.BooleanField(db_index=True, default=False)),
                ("deleted_at", models.DateTimeField(blank=True, null=True)),
                ("cod_amount", models.DecimalField(decimal_places=2, default=Decimal("0.00"), max_digits=12)),
                ("freight_charge", models.DecimalField(decimal_places=2, default=Decimal("0.00"), max_digits=10)),
                ("cod_fee", models.DecimalField(decimal_places=2, default=Decimal("0.00"), max_digits=10)),
                ("return_charge", models.DecimalField(decimal_places=2, default=Decimal("0.00"), max_digits=10)),
                ("net_amount", models.DecimalField(decimal_places=2, default=Decimal("0.00"), max_digits=12)),
                (
                    "deleted_by",
                    models.ForeignKey(
                        blank=True,
                        null=True,
                        on_delete=django.db.models.deletion.SET_NULL,
                        related_name="%(class)s_deleted",
                        to=settings.AUTH_USER_MODEL,
                    ),
                ),
                (
                    "parcel",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.RESTRICT,
                        related_name="payout_items",
                        to="courier.parcel",
                    ),
                ),
                (
                    "payout",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="items",
                        to="cod.merchantpayout",
                    ),
                ),
            ],
            options={
                "db_table": "courier_merchant_payout_items",
            },
        ),
        migrations.AddIndex(
            model_name="merchantpayout",
            index=models.Index(fields=["merchant", "status"], name="courier_payout_merch_status_idx"),
        ),
        migrations.AddConstraint(
            model_name="merchantpayoutitem",
            constraint=models.UniqueConstraint(fields=("payout", "parcel"), name="uq_payout_parcel"),
        ),
    ]
