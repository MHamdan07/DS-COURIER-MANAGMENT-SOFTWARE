from decimal import Decimal
from django.db import models
from core.models import SoftDeleteModel
from apps.platform.models import Branch, Company, User
from apps.courier.models import Parcel


class RunsheetStatus(models.TextChoices):
    DRAFT = "draft", "Draft"
    DISPATCHED = "dispatched", "Out on Delivery"
    RECONCILED = "reconciled", "Reconciled & Closed"


class NDRReason(models.TextChoices):
    CUSTOMER_UNAVAILABLE = "customer_unavailable", "Customer Unavailable"
    REFUSED = "refused", "Refused by Consignee"
    INCORRECT_ADDRESS = "incorrect_address", "Incorrect / Incomplete Address"
    PHONE_OFF = "phone_off", "Phone Off / Not Responding"
    PREMISE_CLOSED = "premise_closed", "Office / Shop Closed"
    RESCHEDULED = "rescheduled", "Customer Requested Reschedule"


class DeliveryRunsheet(SoftDeleteModel):
    company = models.ForeignKey(Company, on_delete=models.RESTRICT)
    branch = models.ForeignKey(Branch, on_delete=models.RESTRICT, related_name="runsheets")
    runsheet_no = models.CharField(max_length=50, unique=True, db_index=True)
    rider = models.ForeignKey(User, on_delete=models.RESTRICT, related_name="runsheets")
    runsheet_date = models.DateField(auto_now_add=True)

    status = models.CharField(max_length=30, choices=RunsheetStatus.choices, default=RunsheetStatus.DRAFT, db_index=True)
    total_assigned = models.PositiveIntegerField(default=0)
    total_delivered = models.PositiveIntegerField(default=0)
    total_failed = models.PositiveIntegerField(default=0)

    total_expected_cash = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal("0.00"))
    total_collected_cash = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal("0.00"))

    dispatched_at = models.DateTimeField(null=True, blank=True)
    reconciled_at = models.DateTimeField(null=True, blank=True)
    created_by = models.ForeignKey(User, on_delete=models.RESTRICT, null=True, blank=True, related_name="created_runsheets")

    class Meta:
        db_table = "courier_runsheets"
        indexes = [
            models.Index(fields=["rider", "status"]),
            models.Index(fields=["branch", "runsheet_date"]),
        ]

    def __str__(self):
        return f"{self.runsheet_no} - Rider: {self.rider.username} [{self.status}]"


class RunsheetItem(SoftDeleteModel):
    runsheet = models.ForeignKey(DeliveryRunsheet, on_delete=models.CASCADE, related_name="items")
    parcel = models.ForeignKey(Parcel, on_delete=models.RESTRICT, related_name="runsheet_entries")

    delivered_at = models.DateTimeField(null=True, blank=True)
    attempt_at = models.DateTimeField(null=True, blank=True)
    cash_collected = models.DecimalField(max_digits=10, decimal_places=2, default=Decimal("0.00"))
    receiver_name = models.CharField(max_length=150, null=True, blank=True)
    receiver_signature = models.TextField(null=True, blank=True, help_text="Base64 PNG signature")
    delivery_photo = models.FileField(upload_to="courier/pod_photos/%Y/%m/", null=True, blank=True)
    delivery_latitude = models.DecimalField(max_digits=10, decimal_places=7, null=True, blank=True)
    delivery_longitude = models.DecimalField(max_digits=10, decimal_places=7, null=True, blank=True)

    ndr_reason = models.CharField(max_length=100, choices=NDRReason.choices, null=True, blank=True)
    ndr_notes = models.TextField(null=True, blank=True)

    class Meta:
        db_table = "courier_runsheet_items"
        constraints = [
            models.UniqueConstraint(fields=["runsheet", "parcel"], name="uq_runsheet_parcel")
        ]

    def __str__(self):
        return f"{self.runsheet.runsheet_no} - {self.parcel.tracking_number}"
