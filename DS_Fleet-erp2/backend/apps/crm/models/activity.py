from django.db import models
from core.models import BaseModel
from apps.crm.models.lead import Lead


class ActivityType(models.TextChoices):
    CALL = "Call", "Call"
    MEETING = "Meeting", "Meeting"
    EMAIL = "Email", "Email"
    SITE_VISIT = "Site Visit", "Site Visit"
    TASK = "Task", "Task"


class ActivityStatus(models.TextChoices):
    OPEN = "open", "Open"
    DONE = "done", "Done"


class Activity(BaseModel):
    """
    Follow-up activities and tasks linked to a Lead, or optionally to an existing Customer.
    """

    lead = models.ForeignKey(
        Lead,
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name="activities",
    )
    customer = models.ForeignKey(
        "masterdata.Customer",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="crm_activities",
    )
    activity_type = models.CharField(
        max_length=50,
        choices=ActivityType.choices,
        default=ActivityType.CALL,
    )
    subject = models.CharField(max_length=255)
    due_at = models.DateTimeField(null=True, blank=True)
    assigned_to = models.ForeignKey(
        "platform.User",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="crm_assigned_activities",
    )
    notes = models.TextField(blank=True, default="")
    status = models.CharField(
        max_length=20,
        choices=ActivityStatus.choices,
        default=ActivityStatus.OPEN,
        db_index=True,
    )
    completed_at = models.DateTimeField(null=True, blank=True)
    completed_by = models.ForeignKey(
        "platform.User",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="crm_completed_activities",
    )
    company = models.ForeignKey(
        "platform.Company",
        on_delete=models.RESTRICT,
        null=True,
        blank=True,
        related_name="crm_activities",
    )

    class Meta:
        db_table = "crm_activities"
        ordering = ["due_at", "-created_at"]

    def __str__(self):
        return f"{self.activity_type} - {self.subject} ({self.status})"
