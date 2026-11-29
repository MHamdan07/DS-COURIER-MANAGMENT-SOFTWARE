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
            name="Bag",
            fields=[
                ("id", models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False)),
                ("created_at", models.DateTimeField(auto_now_add=True, db_index=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("is_deleted", models.BooleanField(db_index=True, default=False)),
                ("deleted_at", models.DateTimeField(blank=True, null=True)),
                ("bag_number", models.CharField(db_index=True, max_length=50, unique=True)),
                ("seal_number", models.CharField(blank=True, max_length=50, null=True, unique=True)),
                (
                    "status",
                    models.CharField(
                        choices=[
                            ("open", "Open (Scanning)"),
                            ("sealed", "Sealed"),
                            ("in_transit", "In Transit"),
                            ("received", "Received at Destination Hub"),
                            ("debagged", "Debagged"),
                        ],
                        db_index=True,
                        default="open",
                        max_length=30,
                    ),
                ),
                ("total_parcels", models.PositiveIntegerField(default=0)),
                ("total_weight_kg", models.DecimalField(decimal_places=3, default=Decimal("0.000"), max_digits=10)),
                ("sealed_at", models.DateTimeField(blank=True, null=True)),
                ("received_at", models.DateTimeField(blank=True, null=True)),
                ("debagged_at", models.DateTimeField(blank=True, null=True)),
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
                        on_delete=django.db.models.deletion.RESTRICT,
                        related_name="created_bags",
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
                    "destination_branch",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.RESTRICT,
                        related_name="inbound_bags",
                        to="platform.branch",
                    ),
                ),
                (
                    "origin_branch",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.RESTRICT,
                        related_name="outbound_bags",
                        to="platform.branch",
                    ),
                ),
            ],
            options={
                "db_table": "courier_bags",
            },
        ),
        migrations.CreateModel(
            name="BagItem",
            fields=[
                ("id", models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False)),
                ("created_at", models.DateTimeField(auto_now_add=True, db_index=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("is_deleted", models.BooleanField(db_index=True, default=False)),
                ("deleted_at", models.DateTimeField(blank=True, null=True)),
                ("scanned_at", models.DateTimeField(auto_now_add=True)),
                ("is_received", models.BooleanField(default=False)),
                (
                    "bag",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="items",
                        to="hub_ops.bag",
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
                    "parcel",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.RESTRICT,
                        related_name="bagged_items",
                        to="courier.parcel",
                    ),
                ),
            ],
            options={
                "db_table": "courier_bag_items",
            },
        ),
        migrations.CreateModel(
            name="Manifest",
            fields=[
                ("id", models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False)),
                ("created_at", models.DateTimeField(auto_now_add=True, db_index=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("is_deleted", models.BooleanField(db_index=True, default=False)),
                ("deleted_at", models.DateTimeField(blank=True, null=True)),
                ("manifest_number", models.CharField(db_index=True, max_length=50, unique=True)),
                ("vehicle_number", models.CharField(help_text="Truck or delivery vehicle registration number", max_length=50)),
                ("driver_name", models.CharField(max_length=100)),
                ("driver_phone", models.CharField(max_length=30)),
                ("container_seal_number", models.CharField(blank=True, max_length=50, null=True)),
                (
                    "status",
                    models.CharField(
                        choices=[
                            ("draft", "Draft"),
                            ("dispatched", "Dispatched / In Transit"),
                            ("received", "Received at Destination Hub"),
                            ("completed", "Completed"),
                        ],
                        db_index=True,
                        default="draft",
                        max_length=30,
                    ),
                ),
                ("total_bags", models.PositiveIntegerField(default=0)),
                ("total_parcels", models.PositiveIntegerField(default=0)),
                ("total_weight_kg", models.DecimalField(decimal_places=3, default=Decimal("0.000"), max_digits=12)),
                ("dispatched_at", models.DateTimeField(blank=True, null=True)),
                ("received_at", models.DateTimeField(blank=True, null=True)),
                ("remarks", models.TextField(blank=True, null=True)),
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
                        on_delete=django.db.models.deletion.RESTRICT,
                        related_name="created_manifests",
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
                    "destination_branch",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.RESTRICT,
                        related_name="inbound_manifests",
                        to="platform.branch",
                    ),
                ),
                (
                    "origin_branch",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.RESTRICT,
                        related_name="outbound_manifests",
                        to="platform.branch",
                    ),
                ),
                (
                    "received_by",
                    models.ForeignKey(
                        blank=True,
                        null=True,
                        on_delete=django.db.models.deletion.RESTRICT,
                        related_name="received_manifests",
                        to=settings.AUTH_USER_MODEL,
                    ),
                ),
            ],
            options={
                "db_table": "courier_manifests",
            },
        ),
        migrations.CreateModel(
            name="ManifestItem",
            fields=[
                ("id", models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False)),
                ("created_at", models.DateTimeField(auto_now_add=True, db_index=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("is_deleted", models.BooleanField(db_index=True, default=False)),
                ("deleted_at", models.DateTimeField(blank=True, null=True)),
                ("scanned_at", models.DateTimeField(auto_now_add=True)),
                ("is_received", models.BooleanField(default=False)),
                ("discrepancy_note", models.CharField(blank=True, max_length=255, null=True)),
                (
                    "bag",
                    models.ForeignKey(
                        blank=True,
                        null=True,
                        on_delete=django.db.models.deletion.RESTRICT,
                        related_name="manifest_entries",
                        to="hub_ops.bag",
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
                    "loose_parcel",
                    models.ForeignKey(
                        blank=True,
                        null=True,
                        on_delete=django.db.models.deletion.RESTRICT,
                        related_name="manifest_loose_entries",
                        to="courier.parcel",
                    ),
                ),
                (
                    "manifest",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="items",
                        to="hub_ops.manifest",
                    ),
                ),
            ],
            options={
                "db_table": "courier_manifest_items",
            },
        ),
        migrations.AddIndex(
            model_name="bag",
            index=models.Index(fields=["status", "destination_branch"], name="courier_bag_status_dest_idx"),
        ),
        migrations.AddIndex(
            model_name="bag",
            index=models.Index(fields=["origin_branch", "created_at"], name="courier_bag_origin_date_idx"),
        ),
        migrations.AddConstraint(
            model_name="bagitem",
            constraint=models.UniqueConstraint(fields=("bag", "parcel"), name="uq_bag_parcel"),
        ),
        migrations.AddIndex(
            model_name="manifest",
            index=models.Index(fields=["status", "destination_branch"], name="courier_mnf_status_dest_idx"),
        ),
        migrations.AddIndex(
            model_name="manifest",
            index=models.Index(fields=["origin_branch", "created_at"], name="courier_mnf_origin_date_idx"),
        ),
    ]
