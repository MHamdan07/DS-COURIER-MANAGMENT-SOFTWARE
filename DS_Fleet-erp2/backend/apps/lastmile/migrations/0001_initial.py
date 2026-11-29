import uuid
from decimal import Decimal
from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):

    initial = True

    dependencies = [
        ("platform", "0025_courier_roles_and_sequences"),
        ("courier", "0001_initial"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name="DeliveryRunsheet",
            fields=[
                ("id", models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False)),
                ("created_at", models.DateTimeField(auto_now_add=True, db_index=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("is_deleted", models.BooleanField(db_index=True, default=False)),
                ("deleted_at", models.DateTimeField(blank=True, null=True)),
                ("runsheet_no", models.CharField(db_index=True, max_length=50, unique=True)),
                ("runsheet_date", models.DateField(auto_now_add=True)),
                (
                    "status",
                    models.CharField(
                        choices=[
                            ("draft", "Draft"),
                            ("dispatched", "Out on Delivery"),
                            ("reconciled", "Reconciled & Closed"),
                        ],
                        db_index=True,
                        default="draft",
                        max_length=30,
                    ),
                ),
                ("total_assigned", models.PositiveIntegerField(default=0)),
                ("total_delivered", models.PositiveIntegerField(default=0)),
                ("total_failed", models.PositiveIntegerField(default=0)),
                ("total_expected_cash", models.DecimalField(decimal_places=2, default=Decimal("0.00"), max_digits=12)),
                ("total_collected_cash", models.DecimalField(decimal_places=2, default=Decimal("0.00"), max_digits=12)),
                ("dispatched_at", models.DateTimeField(blank=True, null=True)),
                ("reconciled_at", models.DateTimeField(blank=True, null=True)),
                (
                    "branch",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.RESTRICT,
                        related_name="runsheets",
                        to="platform.branch",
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
                    "created_by",
                    models.ForeignKey(
                        blank=True,
                        null=True,
                        on_delete=django.db.models.deletion.RESTRICT,
                        related_name="created_runsheets",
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
                    "rider",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.RESTRICT,
                        related_name="runsheets",
                        to=settings.AUTH_USER_MODEL,
                    ),
                ),
            ],
            options={
                "db_table": "courier_runsheets",
            },
        ),
        migrations.CreateModel(
            name="RunsheetItem",
            fields=[
                ("id", models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False)),
                ("created_at", models.DateTimeField(auto_now_add=True, db_index=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("is_deleted", models.BooleanField(db_index=True, default=False)),
                ("deleted_at", models.DateTimeField(blank=True, null=True)),
                ("delivered_at", models.DateTimeField(blank=True, null=True)),
                ("attempt_at", models.DateTimeField(blank=True, null=True)),
                ("cash_collected", models.DecimalField(decimal_places=2, default=Decimal("0.00"), max_digits=10)),
                ("receiver_name", models.CharField(blank=True, max_length=150, null=True)),
                ("receiver_signature", models.TextField(blank=True, help_text="Base64 PNG signature", null=True)),
                ("delivery_photo", models.FileField(blank=True, null=True, upload_to="courier/pod_photos/%Y/%m/")),
                ("delivery_latitude", models.DecimalField(blank=True, decimal_places=7, max_digits=10, null=True)),
                ("delivery_longitude", models.DecimalField(blank=True, decimal_places=7, max_digits=10, null=True)),
                (
                    "ndr_reason",
                    models.CharField(
                        blank=True,
                        choices=[
                            ("customer_unavailable", "Customer Unavailable"),
                            ("refused", "Refused by Consignee"),
                            ("incorrect_address", "Incorrect / Incomplete Address"),
                            ("phone_off", "Phone Off / Not Responding"),
                            ("premise_closed", "Office / Shop Closed"),
                            ("rescheduled", "Customer Requested Reschedule"),
                        ],
                        max_length=100,
                        null=True,
                    ),
                ),
                ("ndr_notes", models.TextField(blank=True, null=True)),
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
                        related_name="runsheet_entries",
                        to="courier.parcel",
                    ),
                ),
                (
                    "runsheet",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="items",
                        to="lastmile.deliveryrunsheet",
                    ),
                ),
            ],
            options={
                "db_table": "courier_runsheet_items",
            },
        ),
        migrations.AddIndex(
            model_name="deliveryrunsheet",
            index=models.Index(fields=["rider", "status"], name="courier_drs_rider_status_idx"),
        ),
        migrations.AddIndex(
            model_name="deliveryrunsheet",
            index=models.Index(fields=["branch", "runsheet_date"], name="courier_drs_branch_date_idx"),
        ),
        migrations.AddConstraint(
            model_name="runsheetitem",
            constraint=models.UniqueConstraint(fields=("runsheet", "parcel"), name="uq_runsheet_parcel"),
        ),
    ]
