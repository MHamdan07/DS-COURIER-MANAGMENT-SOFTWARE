from django.contrib import admin
from .models import DailyDigest, DigestSettings


@admin.register(DigestSettings)
class DigestSettingsAdmin(admin.ModelAdmin):
    list_display = (
        "company",
        "enabled",
        "send_time",
        "timezone",
        "email_enabled",
        "created_at",
        "updated_at",
    )
    list_editable = ("enabled", "send_time")
    list_filter = ("enabled", "timezone", "email_enabled")
    search_fields = ("company__name", "company__code")
    readonly_fields = ("created_at", "updated_at", "created_by", "updated_by")
    fields = (
        "company",
        "enabled",
        "send_time",
        "timezone",
        "email_enabled",
        "unavailable_feature_types",
        "recipient_roles",
        "created_at",
        "updated_at",
    )


@admin.register(DailyDigest)
class DailyDigestAdmin(admin.ModelAdmin):
    list_display = (
        "company",
        "branch",
        "digest_date",
        "status",
        "email_status",
        "email_recipient_count",
        "emailed_at",
        "created_at",
    )
    list_filter = ("status", "email_status", "digest_date", "company")
    search_fields = ("company__name", "company__code", "text", "error", "email_error")
    readonly_fields = (
        "created_at",
        "updated_at",
        "created_by",
        "updated_by",
        "emailed_at",
        "email_recipient_count",
        "email_error",
    )
