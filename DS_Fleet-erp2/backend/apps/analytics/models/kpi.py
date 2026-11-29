from django.db import models
from core.models import BaseModel


class KPIUnit(models.TextChoices):
    CURRENCY = "currency", "Currency"
    CURRENCY_PER_KM = "currency_per_km", "Currency per Km"
    PERCENT = "percent", "Percent"
    KM_PER_LITRE = "km_per_litre", "Km per Litre"
    COUNT = "count", "Count"
    DAYS = "days", "Days"


class KPIDefinition(BaseModel):
    code = models.CharField(max_length=50, unique=True, db_index=True)
    name = models.CharField(max_length=150)
    unit = models.CharField(max_length=30, choices=KPIUnit.choices)
    description = models.TextField()

    class Meta:
        db_table = "kpi_definitions"
        ordering = ["code"]
        indexes = [
            models.Index(fields=["code"], name="idx_kpi_definitions_code"),
        ]

    def __str__(self):
        return f"{self.name} ({self.code})"
