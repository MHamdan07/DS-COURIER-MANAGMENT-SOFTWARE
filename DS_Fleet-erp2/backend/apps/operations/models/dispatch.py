from django.db import models
from core.models import BaseModel
from apps.platform.models import User
from apps.masterdata.models import Driver, Vehicle
from .job import Job


class DispatchStatus(models.TextChoices):
    PLANNED = "planned", "Planned"
    AUTHORIZED = "authorized", "Authorized"
    CONFIRMED = "confirmed", "Confirmed"
    CANCELLED = "cancelled", "Cancelled"


class Dispatch(BaseModel):
    job = models.ForeignKey(
        Job,
        on_delete=models.RESTRICT,
        db_column="job_id",
        related_name="dispatches",
    )
    vehicle = models.ForeignKey(
        Vehicle,
        on_delete=models.RESTRICT,
        db_column="vehicle_id",
        related_name="dispatches",
    )
    trailer = models.ForeignKey(
        Vehicle,
        on_delete=models.RESTRICT,
        null=True,
        blank=True,
        db_column="trailer_id",
        related_name="trailer_dispatches",
    )
    driver = models.ForeignKey(
        Driver,
        on_delete=models.RESTRICT,
        null=True,
        blank=True,
        db_column="driver_id",
        related_name="dispatches",
    )
    planned_departure_at = models.DateTimeField()
    eta_at = models.DateTimeField(null=True, blank=True)
    status = models.CharField(
        max_length=20,
        choices=DispatchStatus.choices,
        default=DispatchStatus.PLANNED,
    )
    authorized_by = models.ForeignKey(
        User,
        on_delete=models.RESTRICT,
        null=True,
        blank=True,
        db_column="authorized_by",
        related_name="authorized_dispatches",
    )
    confirmed_at = models.DateTimeField(null=True, blank=True)
    is_active = models.BooleanField(default=True)

    class Meta:
        db_table = "dispatches"
        constraints = [
            models.CheckConstraint(
                condition=models.Q(eta_at__isnull=True)
                | models.Q(eta_at__gte=models.F("planned_departure_at")),
                name="chk_dispatches_eta",
            ),
            models.UniqueConstraint(
                fields=["job"],
                condition=models.Q(is_active=True),
                name="uq_dispatches_active_job",
            ),
        ]

    def save(self, *args, **kwargs):
        if self.status in [DispatchStatus.CANCELLED, "replaced"]:
            self.is_active = False
            update_fields = kwargs.get("update_fields")
            if update_fields is not None and "is_active" not in update_fields:
                kwargs["update_fields"] = list(update_fields) + ["is_active"]
        super().save(*args, **kwargs)

    def __str__(self):
        return f"Dispatch {self.id} for Job {self.job.job_no} ({self.status})"
