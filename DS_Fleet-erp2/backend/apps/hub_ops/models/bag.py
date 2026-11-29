from decimal import Decimal
from django.db import models
from core.models import SoftDeleteModel
from apps.platform.models import Branch, Company, User
from apps.courier.models import Parcel


class BagStatus(models.TextChoices):
    OPEN = "open", "Open (Scanning)"
    SEALED = "sealed", "Sealed"
    IN_TRANSIT = "in_transit", "In Transit"
    RECEIVED = "received", "Received at Destination Hub"
    DEBAGGED = "debagged", "Debagged"


class Bag(SoftDeleteModel):
    company = models.ForeignKey(Company, on_delete=models.RESTRICT)
    bag_number = models.CharField(max_length=50, unique=True, db_index=True)
    seal_number = models.CharField(max_length=50, unique=True, null=True, blank=True)
    origin_branch = models.ForeignKey(Branch, on_delete=models.RESTRICT, related_name="outbound_bags")
    destination_branch = models.ForeignKey(Branch, on_delete=models.RESTRICT, related_name="inbound_bags")
    
    status = models.CharField(max_length=30, choices=BagStatus.choices, default=BagStatus.OPEN, db_index=True)
    total_parcels = models.PositiveIntegerField(default=0)
    total_weight_kg = models.DecimalField(max_digits=10, decimal_places=3, default=Decimal("0.000"))
    created_by = models.ForeignKey(User, on_delete=models.RESTRICT, related_name="created_bags")
    sealed_at = models.DateTimeField(null=True, blank=True)
    received_at = models.DateTimeField(null=True, blank=True)
    debagged_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "courier_bags"
        indexes = [
            models.Index(fields=["status", "destination_branch"]),
            models.Index(fields=["origin_branch", "created_at"]),
        ]

    def __str__(self):
        return f"{self.bag_number} ({self.origin_branch.code} -> {self.destination_branch.code}) [{self.status}]"


class BagItem(SoftDeleteModel):
    bag = models.ForeignKey(Bag, on_delete=models.CASCADE, related_name="items")
    parcel = models.ForeignKey(Parcel, on_delete=models.RESTRICT, related_name="bagged_items")
    scanned_at = models.DateTimeField(auto_now_add=True)
    is_received = models.BooleanField(default=False)

    class Meta:
        db_table = "courier_bag_items"
        constraints = [
            models.UniqueConstraint(fields=["bag", "parcel"], name="uq_bag_parcel")
        ]

    def __str__(self):
        return f"Bag {self.bag.bag_number} - Parcel {self.parcel.tracking_number}"
