from decimal import Decimal
from django.db import models
from core.models import SoftDeleteModel
from apps.platform.models import Branch, Company, User
from apps.courier.models import Parcel
from .bag import Bag


class ManifestStatus(models.TextChoices):
    DRAFT = "draft", "Draft"
    DISPATCHED = "dispatched", "Dispatched / In Transit"
    RECEIVED = "received", "Received at Destination Hub"
    COMPLETED = "completed", "Completed"


class Manifest(SoftDeleteModel):
    company = models.ForeignKey(Company, on_delete=models.RESTRICT)
    manifest_number = models.CharField(max_length=50, unique=True, db_index=True)
    origin_branch = models.ForeignKey(Branch, on_delete=models.RESTRICT, related_name="outbound_manifests")
    destination_branch = models.ForeignKey(Branch, on_delete=models.RESTRICT, related_name="inbound_manifests")
    
    vehicle_number = models.CharField(max_length=50, help_text="Truck or delivery vehicle registration number")
    driver_name = models.CharField(max_length=100)
    driver_phone = models.CharField(max_length=30)
    container_seal_number = models.CharField(max_length=50, null=True, blank=True)
    
    status = models.CharField(max_length=30, choices=ManifestStatus.choices, default=ManifestStatus.DRAFT, db_index=True)
    total_bags = models.PositiveIntegerField(default=0)
    total_parcels = models.PositiveIntegerField(default=0)
    total_weight_kg = models.DecimalField(max_digits=12, decimal_places=3, default=Decimal("0.000"))
    
    dispatched_at = models.DateTimeField(null=True, blank=True)
    received_at = models.DateTimeField(null=True, blank=True)
    created_by = models.ForeignKey(User, on_delete=models.RESTRICT, related_name="created_manifests")
    received_by = models.ForeignKey(User, on_delete=models.RESTRICT, null=True, blank=True, related_name="received_manifests")
    remarks = models.TextField(null=True, blank=True)

    class Meta:
        db_table = "courier_manifests"
        indexes = [
            models.Index(fields=["status", "destination_branch"]),
            models.Index(fields=["origin_branch", "created_at"]),
        ]

    def __str__(self):
        return f"{self.manifest_number} ({self.origin_branch.code} -> {self.destination_branch.code}) [{self.status}]"


class ManifestItem(SoftDeleteModel):
    manifest = models.ForeignKey(Manifest, on_delete=models.CASCADE, related_name="items")
    bag = models.ForeignKey(Bag, on_delete=models.RESTRICT, null=True, blank=True, related_name="manifest_entries")
    loose_parcel = models.ForeignKey(Parcel, on_delete=models.RESTRICT, null=True, blank=True, related_name="manifest_loose_entries")
    scanned_at = models.DateTimeField(auto_now_add=True)
    is_received = models.BooleanField(default=False)
    discrepancy_note = models.CharField(max_length=255, null=True, blank=True)

    class Meta:
        db_table = "courier_manifest_items"

    def __str__(self):
        if self.bag:
            return f"Manifest {self.manifest.manifest_number} - Bag {self.bag.bag_number}"
        return f"Manifest {self.manifest.manifest_number} - Loose {self.loose_parcel.tracking_number if self.loose_parcel else 'N/A'}"
