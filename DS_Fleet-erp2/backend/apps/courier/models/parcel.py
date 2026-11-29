from decimal import Decimal
from django.db import models
from django.utils import timezone
from core.models import SoftDeleteModel, BaseModel
from apps.platform.models import Company, Branch, User
from apps.masterdata.models import City, Customer


class ParcelStatus(models.TextChoices):
    BOOKED = "booked", "Booked"
    PICKED_UP = "picked_up", "Picked Up"
    ARRIVED_HUB = "arrived_hub", "Arrived at Hub"
    IN_TRANSIT = "in_transit", "In Transit"
    ARRIVED_DEST_HUB = "arrived_dest_hub", "Arrived at Dest Hub"
    OUT_FOR_DELIVERY = "out_for_delivery", "Out for Delivery"
    DELIVERED = "delivered", "Delivered"
    FAILED_NDR = "failed_ndr", "Failed Attempt (NDR)"
    RETURNED_RTO = "returned_rto", "Returned to Origin (RTO)"
    CANCELLED = "cancelled", "Cancelled"


class PaymentStatus(models.TextChoices):
    UNPAID = "unpaid", "Unpaid"
    COLLECTED = "collected", "Collected by Rider"
    DEPOSITED = "deposited", "Deposited at Branch"
    REMITTED = "remitted", "Remitted to Merchant"


class ParcelType(models.TextChoices):
    GENERAL = "general", "General Goods"
    APPAREL = "apparel", "Apparel & Fashion"
    ELECTRONICS = "electronics", "Electronics"
    FRAGILE = "fragile", "Fragile Item"
    DOCUMENT = "document", "Document / Flyer"


class Parcel(SoftDeleteModel):
    company = models.ForeignKey(Company, on_delete=models.RESTRICT, related_name="parcels")
    origin_branch = models.ForeignKey(Branch, on_delete=models.RESTRICT, related_name="origin_parcels")
    destination_city = models.ForeignKey(City, on_delete=models.RESTRICT, related_name="destination_parcels")
    destination_branch = models.ForeignKey(
        Branch, on_delete=models.RESTRICT, null=True, blank=True, related_name="destination_assigned_parcels"
    )

    tracking_number = models.CharField(max_length=50, unique=True, db_index=True)
    merchant_reference_no = models.CharField(max_length=100, null=True, blank=True, db_index=True)
    shipper = models.ForeignKey(Customer, on_delete=models.RESTRICT, related_name="shipped_parcels")

    # Consignee Information
    consignee_name = models.CharField(max_length=150)
    consignee_phone = models.CharField(max_length=30, db_index=True)
    consignee_alternate_phone = models.CharField(max_length=30, null=True, blank=True)
    consignee_address = models.TextField()
    destination_zone = models.CharField(max_length=100, null=True, blank=True)

    # Package Specifications
    parcel_type = models.CharField(max_length=30, choices=ParcelType.choices, default=ParcelType.GENERAL)
    pieces = models.PositiveIntegerField(default=1)
    actual_weight_kg = models.DecimalField(max_digits=8, decimal_places=3, default=Decimal("0.500"))
    length_cm = models.DecimalField(max_digits=6, decimal_places=1, default=Decimal("15.0"))
    width_cm = models.DecimalField(max_digits=6, decimal_places=1, default=Decimal("15.0"))
    height_cm = models.DecimalField(max_digits=6, decimal_places=1, default=Decimal("10.0"))
    volumetric_weight_kg = models.DecimalField(max_digits=8, decimal_places=3, editable=False)
    chargeable_weight_kg = models.DecimalField(max_digits=8, decimal_places=3, editable=False)

    # Financials (PKR)
    cod_amount = models.DecimalField(
        max_digits=12, decimal_places=2, default=Decimal("0.00"), help_text="Cash to collect from customer in PKR"
    )
    delivery_fee = models.DecimalField(max_digits=10, decimal_places=2, default=Decimal("0.00"))
    cod_fee = models.DecimalField(max_digits=10, decimal_places=2, default=Decimal("0.00"))
    total_charges = models.DecimalField(max_digits=10, decimal_places=2, default=Decimal("0.00"))

    # Operational Status
    status = models.CharField(max_length=30, choices=ParcelStatus.choices, default=ParcelStatus.BOOKED, db_index=True)
    payment_status = models.CharField(max_length=30, choices=PaymentStatus.choices, default=PaymentStatus.UNPAID)
    delivery_attempts = models.PositiveIntegerField(default=0)
    special_instructions = models.TextField(null=True, blank=True)
    booked_by = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True, related_name="booked_parcels")

    class Meta:
        db_table = "courier_parcels"
        indexes = [
            models.Index(fields=["status", "destination_city"], name="idx_parcel_status_city"),
            models.Index(fields=["shipper", "created_at"], name="idx_parcel_shipper_date"),
            models.Index(fields=["consignee_phone"], name="idx_parcel_phone"),
        ]
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.tracking_number} -> {self.destination_city.name} (COD: PKR {self.cod_amount})"

    def save(self, *args, **kwargs):
        # Volumetric Weight = (L x W x H) / 5000
        vol_wt = (Decimal(str(self.length_cm)) * Decimal(str(self.width_cm)) * Decimal(str(self.height_cm))) / Decimal("5000.0")
        self.volumetric_weight_kg = round(vol_wt, 3)
        self.chargeable_weight_kg = max(Decimal(str(self.actual_weight_kg)), self.volumetric_weight_kg)
        self.total_charges = Decimal(str(self.delivery_fee)) + Decimal(str(self.cod_fee))
        
        is_new = self._state.adding
        super().save(*args, **kwargs)

        # Log initial tracking event upon creation
        if is_new:
            ParcelTrackingEvent.objects.create(
                parcel=self,
                status=self.status,
                location_name=self.origin_branch.name,
                notes="Parcel booked and consignment note generated.",
                created_by=self.booked_by,
            )


class ParcelTrackingEvent(BaseModel):
    parcel = models.ForeignKey(Parcel, on_delete=models.CASCADE, related_name="tracking_events")
    status = models.CharField(max_length=30, choices=ParcelStatus.choices)
    location_name = models.CharField(max_length=150)
    notes = models.TextField(null=True, blank=True)
    created_by = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True)

    class Meta:
        db_table = "courier_parcel_tracking_events"
        ordering = ["created_at"]

    def __str__(self):
        return f"{self.parcel.tracking_number} - {self.status} at {self.location_name}"
