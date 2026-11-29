from django.db import models
from core.models import BaseModel, SoftDeleteModel


DOCUMENT_APPLIES_TO_CHOICES = [
    ("vehicle", "Vehicle"),
    ("driver", "Driver"),
    ("customer", "Customer"),
    ("vendor", "Vendor"),
    ("incident", "Incident"),
    ("contract", "Contract"),
]

DOCUMENT_STATUS_CHOICES = [
    ("valid", "Valid"),
    ("expired", "Expired"),
]

INCIDENT_TYPE_CHOICES = [
    ("incident", "Operational Incident"),
    ("accident", "Vehicle Accident"),
]


class DocumentType(BaseModel):
    code = models.CharField(max_length=50, unique=True)
    name = models.CharField(max_length=150)
    applies_to = models.CharField(
        max_length=20,
        choices=DOCUMENT_APPLIES_TO_CHOICES,
    )
    requires_expiry = models.BooleanField(default=False)
    alert_days_before = models.IntegerField(default=30)

    class Meta:
        db_table = "document_types"
        constraints = [
            models.CheckConstraint(
                condition=models.Q(alert_days_before__gte=0),
                name="chk_document_types_alert_days",
            ),
        ]
        ordering = ["code"]

    def __str__(self):
        return f"{self.name} ({self.code})"


class Document(SoftDeleteModel):
    company = models.ForeignKey(
        "platform.Company",
        on_delete=models.RESTRICT,
        db_column="company_id",
        related_name="documents",
    )
    document_type = models.ForeignKey(
        DocumentType,
        on_delete=models.RESTRICT,
        db_column="document_type_id",
        related_name="documents",
    )
    entity_type = models.CharField(
        max_length=50,
        help_text="Target entity type: vehicle, driver, customer, vendor, incident, contract",
    )
    entity_id = models.UUIDField(help_text="Primary key UUID of the target entity")
    document_no = models.CharField(max_length=100, null=True, blank=True)
    issue_date = models.DateField(null=True, blank=True)
    expiry_date = models.DateField(null=True, blank=True)
    file_url = models.CharField(max_length=500, null=True, blank=True)
    file_name = models.CharField(max_length=255, null=True, blank=True)
    status = models.CharField(
        max_length=20,
        choices=DOCUMENT_STATUS_CHOICES,
        default="valid",
    )
    uploaded_by = models.ForeignKey(
        "platform.User",
        on_delete=models.RESTRICT,
        null=True,
        blank=True,
        db_column="uploaded_by",
        related_name="+",
    )

    class Meta:
        db_table = "documents"
        indexes = [
            models.Index(fields=["entity_type", "entity_id"], name="idx_documents_entity"),
            models.Index(fields=["expiry_date"], name="idx_documents_expiry_date"),
        ]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(expiry_date__isnull=True)
                | models.Q(issue_date__isnull=True)
                | models.Q(expiry_date__gte=models.F("issue_date")),
                name="chk_documents_dates",
            ),
        ]
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.document_type.code} - {self.document_no or self.file_name or self.id}"


class Incident(BaseModel):
    company = models.ForeignKey(
        "platform.Company",
        on_delete=models.RESTRICT,
        db_column="company_id",
        related_name="incidents",
    )
    incident_type = models.CharField(
        max_length=20,
        choices=INCIDENT_TYPE_CHOICES,
    )
    occurred_at = models.DateTimeField()
    driver = models.ForeignKey(
        "masterdata.Driver",
        on_delete=models.RESTRICT,
        null=True,
        blank=True,
        db_column="driver_id",
        related_name="incidents",
    )
    vehicle = models.ForeignKey(
        "masterdata.Vehicle",
        on_delete=models.RESTRICT,
        null=True,
        blank=True,
        db_column="vehicle_id",
        related_name="incidents",
    )
    trip = models.ForeignKey(
        "operations.Trip",
        on_delete=models.RESTRICT,
        null=True,
        blank=True,
        db_column="trip_id",
        related_name="incidents",
    )
    location = models.ForeignKey(
        "masterdata.Location",
        on_delete=models.RESTRICT,
        null=True,
        blank=True,
        db_column="location_id",
        related_name="incidents",
    )
    description = models.TextField()

    class Meta:
        db_table = "incidents"
        constraints = [
            models.CheckConstraint(
                condition=models.Q(driver__isnull=False) | models.Q(vehicle__isnull=False),
                name="chk_incidents_target",
            ),
        ]
        ordering = ["-occurred_at"]

    def __str__(self):
        return f"{self.incident_type} at {self.occurred_at}"
