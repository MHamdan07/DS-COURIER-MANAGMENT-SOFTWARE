from django.db import models
from core.models import BaseModel
from apps.platform.models import Branch, Company
from apps.masterdata.models import Location, Vendor


class WorkshopType(models.TextChoices):
    IN_HOUSE = "in_house", "In-House"
    OUTSOURCED = "outsourced", "Outsourced"


class WorkshopStatus(models.TextChoices):
    ACTIVE = "active", "Active"
    INACTIVE = "inactive", "Inactive"


class ServiceCategory(BaseModel):
    code = models.CharField(max_length=100, unique=True)
    name = models.CharField(max_length=255)
    is_active = models.BooleanField(default=True)

    class Meta:
        db_table = "service_categories"
        verbose_name_plural = "Service categories"

    def __str__(self):
        return f"{self.code} - {self.name}"


class Workshop(BaseModel):
    company = models.ForeignKey(
        Company,
        on_delete=models.RESTRICT,
        db_column="company_id",
        related_name="workshops",
    )
    code = models.CharField(max_length=50)
    name = models.CharField(max_length=255)
    workshop_type = models.CharField(
        max_length=20,
        choices=WorkshopType.choices,
    )
    branch = models.ForeignKey(
        Branch,
        on_delete=models.RESTRICT,
        null=True,
        blank=True,
        db_column="branch_id",
        related_name="workshops",
    )
    vendor = models.ForeignKey(
        Vendor,
        on_delete=models.RESTRICT,
        null=True,
        blank=True,
        db_column="vendor_id",
        related_name="workshops",
    )
    location = models.ForeignKey(
        Location,
        on_delete=models.RESTRICT,
        null=True,
        blank=True,
        db_column="location_id",
        related_name="workshops",
    )
    labour_rate_per_hour = models.DecimalField(
        max_digits=18,
        decimal_places=2,
        null=True,
        blank=True,
    )
    status = models.CharField(
        max_length=20,
        choices=WorkshopStatus.choices,
        default=WorkshopStatus.ACTIVE,
    )

    class Meta:
        db_table = "workshops"
        constraints = [
            models.UniqueConstraint(
                fields=["company", "code"],
                name="uq_workshops_company_code",
            ),
            models.CheckConstraint(
                condition=(
                    (models.Q(workshop_type="in_house") & models.Q(branch__isnull=False))
                    | (models.Q(workshop_type="outsourced") & models.Q(vendor__isnull=False))
                ),
                name="chk_workshops_type",
            ),
            models.CheckConstraint(
                condition=models.Q(labour_rate_per_hour__isnull=True)
                | models.Q(labour_rate_per_hour__gte=0),
                name="chk_workshops_labour_rate",
            ),
        ]

    def __str__(self):
        return f"{self.code} - {self.name} ({self.workshop_type})"


class WorkshopCapability(BaseModel):
    workshop = models.ForeignKey(
        Workshop,
        on_delete=models.CASCADE,
        db_column="workshop_id",
        related_name="capabilities",
    )
    service_category = models.ForeignKey(
        ServiceCategory,
        on_delete=models.CASCADE,
        db_column="service_category_id",
        related_name="workshop_capabilities",
    )

    class Meta:
        db_table = "workshop_capabilities"
        verbose_name_plural = "Workshop capabilities"
        constraints = [
            models.UniqueConstraint(
                fields=["workshop", "service_category"],
                name="uq_workshop_capabilities",
            ),
        ]

    def __str__(self):
        return f"{self.workshop.code} - {self.service_category.code}"
