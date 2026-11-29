import datetime
from django.core.exceptions import ValidationError
from django.db import models
from core.models import BaseModel


def default_unavailable_feature_types():
    return {"expense_missing_receipt": "Receipt upload not available yet"}


class DigestSettings(BaseModel):
    company = models.OneToOneField(
        "platform.Company",
        on_delete=models.CASCADE,
        db_column="company_id",
        related_name="digest_settings",
    )
    enabled = models.BooleanField(default=False)
    send_time = models.TimeField(default=datetime.time(7, 30))
    timezone = models.CharField(max_length=64, default="Asia/Karachi")
    email_enabled = models.BooleanField(default=False)
    unavailable_feature_types = models.JSONField(
        default=default_unavailable_feature_types,
        blank=True,
        help_text="Dict mapping ExceptionType to user-facing label for unavailable features.",
    )
    recipient_roles = models.JSONField(
        default=list,
        blank=True,
        help_text="List of role codes authorized to receive daily digest emails.",
    )

    class Meta:
        db_table = "digest_settings"
        verbose_name = "Digest Setting"
        verbose_name_plural = "Digest Settings"

    def __str__(self):
        return f"DigestSettings({self.company_id} - enabled={self.enabled}, send_time={self.send_time})"

    def clean(self):
        super().clean()
        from apps.operations.models import ExceptionType
        from apps.platform.models import Role

        if not isinstance(self.unavailable_feature_types, dict):
            raise ValidationError(
                {"unavailable_feature_types": "Must be a dictionary of {exception_type: label}."}
            )

        valid_types = set(ExceptionType.values)
        for exc_type, label in self.unavailable_feature_types.items():
            if exc_type not in valid_types:
                raise ValidationError(
                    {
                        "unavailable_feature_types": f"'{exc_type}' is not a valid ExceptionType."
                    }
                )
            if not isinstance(label, str) or not label.strip():
                raise ValidationError(
                    {"unavailable_feature_types": f"Label for '{exc_type}' cannot be empty."}
                )
            if len(label.strip()) > 100:
                raise ValidationError(
                    {
                        "unavailable_feature_types": f"Label for '{exc_type}' exceeds 100 characters."
                    }
                )

        if not isinstance(self.recipient_roles, list):
            raise ValidationError({"recipient_roles": "Must be a list of role codes."})

        if self.recipient_roles:
            existing_codes = set(Role.objects.values_list("code", flat=True))
            for role_code in self.recipient_roles:
                if not isinstance(role_code, str):
                    raise ValidationError(
                        {"recipient_roles": "Role codes must be strings."}
                    )
                if role_code not in existing_codes:
                    raise ValidationError(
                        {"recipient_roles": f"Role code '{role_code}' does not exist."}
                    )


class DailyDigest(BaseModel):
    class Status(models.TextChoices):
        GENERATED = "generated", "Generated"
        FAILED = "failed", "Failed"

    class EmailStatus(models.TextChoices):
        NOT_SENT = "not_sent", "Not Sent"
        SENT = "sent", "Sent"
        SKIPPED = "skipped", "Skipped"
        FAILED = "failed", "Failed"

    company = models.ForeignKey(
        "platform.Company",
        on_delete=models.CASCADE,
        db_column="company_id",
        related_name="daily_digests",
    )
    branch = models.ForeignKey(
        "platform.Branch",
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        db_column="branch_id",
        related_name="daily_digests",
    )
    digest_date = models.DateField(help_text="The date being summarised (yesterday)")
    facts = models.JSONField(default=dict, blank=True)
    text = models.TextField(blank=True, default="")
    status = models.CharField(
        max_length=20,
        choices=Status.choices,
        default=Status.GENERATED,
    )
    error = models.TextField(blank=True, default="")

    email_status = models.CharField(
        max_length=20,
        choices=EmailStatus.choices,
        default=EmailStatus.NOT_SENT,
    )
    emailed_at = models.DateTimeField(null=True, blank=True)
    email_error = models.TextField(blank=True, default="")
    email_recipient_count = models.IntegerField(default=0)

    class Meta:
        db_table = "daily_digests"
        verbose_name = "Daily Digest"
        verbose_name_plural = "Daily Digests"
        constraints = [
            models.UniqueConstraint(
                fields=["company", "branch", "digest_date"],
                nulls_distinct=False,
                name="uq_daily_digest_company_branch_date",
            )
        ]

    def __str__(self):
        branch_str = self.branch_id if self.branch_id else "company-wide"
        return f"DailyDigest({self.company_id}/{branch_str} - {self.digest_date} - {self.status})"
