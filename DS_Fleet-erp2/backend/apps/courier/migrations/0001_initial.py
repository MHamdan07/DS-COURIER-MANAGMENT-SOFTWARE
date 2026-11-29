import uuid
from decimal import Decimal
import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):

    initial = True

    dependencies = [
        ("masterdata", "0001_initial"),
        ("platform", "0025_courier_roles_and_sequences"),
    ]

    operations = [
        migrations.CreateModel(
            name="CourierTariff",
            fields=[
                ("id", models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("created_by", models.UUIDField(blank=True, null=True)),
                ("updated_by", models.UUIDField(blank=True, null=True)),
                ("deleted_at", models.DateTimeField(blank=True, db_index=True, null=True)),
                ("name", models.CharField(max_length=150)),
                ("is_same_city", models.BooleanField(default=False)),
                ("base_weight_kg", models.DecimalField(decimal_places=3, default=Decimal("0.500"), max_digits=6)),
                ("base_rate", models.DecimalField(decimal_places=2, default=Decimal("150.00"), max_digits=10)),
                ("additional_rate_per_kg", models.DecimalField(decimal_places=2, default=Decimal("80.00"), max_digits=10)),
                ("cod_fee_percentage", models.DecimalField(decimal_places=2, default=Decimal("2.00"), help_text="Percentage fee on COD value", max_digits=5)),
                ("min_cod_fee", models.DecimalField(decimal_places=2, default=Decimal("50.00"), max_digits=8)),
                ("is_active", models.BooleanField(default=True)),
                (
                    "company",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.RESTRICT,
                        related_name="courier_tariffs",
                        to="platform.company",
                    ),
                ),
                (
                    "origin_city",
                    models.ForeignKey(
                        blank=True,
                        null=True,
                        on_delete=django.db.models.deletion.RESTRICT,
                        related_name="origin_tariffs",
                        to="masterdata.city",
                    ),
                ),
                (
                    "destination_city",
                    models.ForeignKey(
                        blank=True,
                        null=True,
                        on_delete=django.db.models.deletion.RESTRICT,
                        related_name="destination_tariffs",
                        to="masterdata.city",
                    ),
                ),
            ],
            options={
                "db_table": "courier_tariffs",
                "ordering": ["-is_same_city", "name"],
            },
        ),
        migrations.CreateModel(
            name="Parcel",
            fields=[
                ("id", models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("created_by", models.UUIDField(blank=True, null=True)),
                ("updated_by", models.UUIDField(blank=True, null=True)),
                ("deleted_at", models.DateTimeField(blank=True, db_index=True, null=True)),
                ("tracking_number", models.CharField(db_index=True, max_length=50, unique=True)),
                ("merchant_reference_no", models.CharField(blank=True, db_index=True, max_length=100, null=True)),
                ("consignee_name", models.CharField(max_length=150)),
                ("consignee_phone", models.CharField(db_index=True, max_length=30)),
                ("consignee_alternate_phone", models.CharField(blank=True, max_length=30, null=True)),
                ("consignee_address", models.TextField()),
                ("destination_zone", models.CharField(blank=True, max_length=100, null=True)),
                (
                    "parcel_type",
                    models.CharField(
                        choices=[
                            ("general", "General Goods"),
                            ("apparel", "Apparel & Fashion"),
                            ("electronics", "Electronics"),
                            ("fragile", "Fragile Item"),
                            ("document", "Document / Flyer"),
                        ],
                        default="general",
                        max_length=30,
                    ),
                ),
                ("pieces", models.PositiveIntegerField(default=1)),
                ("actual_weight_kg", models.DecimalField(decimal_places=3, default=Decimal("0.500"), max_digits=8)),
                ("length_cm", models.DecimalField(decimal_places=1, default=Decimal("15.0"), max_digits=6)),
                ("width_cm", models.DecimalField(decimal_places=1, default=Decimal("15.0"), max_digits=6)),
                ("height_cm", models.DecimalField(decimal_places=1, default=Decimal("10.0"), max_digits=6)),
                ("volumetric_weight_kg", models.DecimalField(decimal_places=3, editable=False, max_digits=8)),
                ("chargeable_weight_kg", models.DecimalField(decimal_places=3, editable=False, max_digits=8)),
                (
                    "cod_amount",
                    models.DecimalField(
                        decimal_places=2,
                        default=Decimal("0.00"),
                        help_text="Cash to collect from customer in PKR",
                        max_digits=12,
                    ),
                ),
                ("delivery_fee", models.DecimalField(decimal_places=2, default=Decimal("0.00"), max_digits=10)),
                ("cod_fee", models.DecimalField(decimal_places=2, default=Decimal("0.00"), max_digits=10)),
                ("total_charges", models.DecimalField(decimal_places=2, default=Decimal("0.00"), max_digits=10)),
                (
                    "status",
                    models.CharField(
                        choices=[
                            ("booked", "Booked"),
                            ("picked_up", "Picked Up"),
                            ("arrived_hub", "Arrived at Hub"),
                            ("in_transit", "In Transit"),
                            ("arrived_dest_hub", "Arrived at Dest Hub"),
                            ("out_for_delivery", "Out for Delivery"),
                            ("delivered", "Delivered"),
                            ("failed_ndr", "Failed Attempt (NDR)"),
                            ("returned_rto", "Returned to Origin (RTO)"),
                            ("cancelled", "Cancelled"),
                        ],
                        db_index=True,
                        default="booked",
                        max_length=30,
                    ),
                ),
                (
                    "payment_status",
                    models.CharField(
                        choices=[
                            ("unpaid", "Unpaid"),
                            ("collected", "Collected by Rider"),
                            ("deposited", "Deposited at Branch"),
                            ("remitted", "Remitted to Merchant"),
                        ],
                        default="unpaid",
                        max_length=30,
                    ),
                ),
                ("delivery_attempts", models.PositiveIntegerField(default=0)),
                ("special_instructions", models.TextField(blank=True, null=True)),
                (
                    "booked_by",
                    models.ForeignKey(
                        blank=True,
                        null=True,
                        on_delete=django.db.models.deletion.SET_NULL,
                        related_name="booked_parcels",
                        to="platform.user",
                    ),
                ),
                (
                    "company",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.RESTRICT,
                        related_name="parcels",
                        to="platform.company",
                    ),
                ),
                (
                    "destination_branch",
                    models.ForeignKey(
                        blank=True,
                        null=True,
                        on_delete=django.db.models.deletion.RESTRICT,
                        related_name="destination_assigned_parcels",
                        to="platform.branch",
                    ),
                ),
                (
                    "destination_city",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.RESTRICT,
                        related_name="destination_parcels",
                        to="masterdata.city",
                    ),
                ),
                (
                    "origin_branch",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.RESTRICT,
                        related_name="origin_parcels",
                        to="platform.branch",
                    ),
                ),
                (
                    "shipper",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.RESTRICT,
                        related_name="shipped_parcels",
                        to="masterdata.customer",
                    ),
                ),
            ],
            options={
                "db_table": "courier_parcels",
                "ordering": ["-created_at"],
            },
        ),
        migrations.CreateModel(
            name="ParcelTrackingEvent",
            fields=[
                ("id", models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("created_by", models.UUIDField(blank=True, null=True)),
                ("updated_by", models.UUIDField(blank=True, null=True)),
                (
                    "status",
                    models.CharField(
                        choices=[
                            ("booked", "Booked"),
                            ("picked_up", "Picked Up"),
                            ("arrived_hub", "Arrived at Hub"),
                            ("in_transit", "In Transit"),
                            ("arrived_dest_hub", "Arrived at Dest Hub"),
                            ("out_for_delivery", "Out for Delivery"),
                            ("delivered", "Delivered"),
                            ("failed_ndr", "Failed Attempt (NDR)"),
                            ("returned_rto", "Returned to Origin (RTO)"),
                            ("cancelled", "Cancelled"),
                        ],
                        max_length=30,
                    ),
                ),
                ("location_name", models.CharField(max_length=150)),
                ("notes", models.TextField(blank=True, null=True)),
                (
                    "parcel",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="tracking_events",
                        to="courier.parcel",
                    ),
                ),
            ],
            options={
                "db_table": "courier_parcel_tracking_events",
                "ordering": ["created_at"],
            },
        ),
        migrations.AddIndex(
            model_name="parcel",
            index=models.Index(fields=["status", "destination_city"], name="idx_parcel_status_city"),
        ),
        migrations.AddIndex(
            model_name="parcel",
            index=models.Index(fields=["shipper", "created_at"], name="idx_parcel_shipper_date"),
        ),
        migrations.AddIndex(
            model_name="parcel",
            index=models.Index(fields=["consignee_phone"], name="idx_parcel_phone"),
        ),
    ]
