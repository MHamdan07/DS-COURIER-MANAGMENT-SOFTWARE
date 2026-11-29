from django.contrib import admin
from .models import (
    Dispatch,
    Job,
    JobCharge,
    JobCommunication,
    OperationException,
    RRR,
    RRRLine,
    Trip,
    TripEvent,
    TripReading,
)


class RRRLineInline(admin.TabularInline):
    model = RRRLine
    extra = 0


@admin.register(RRR)
class RRRAdmin(admin.ModelAdmin):
    list_display = ["rrr_no", "company", "branch", "customer", "priority", "status", "request_date"]
    list_filter = ["status", "priority", "company", "branch"]
    search_fields = ["rrr_no", "customer__name", "customer_reference"]
    inlines = [RRRLineInline]


class JobChargeInline(admin.TabularInline):
    model = JobCharge
    extra = 0


class JobCommunicationInline(admin.TabularInline):
    model = JobCommunication
    extra = 0


@admin.register(Job)
class JobAdmin(admin.ModelAdmin):
    list_display = ["job_no", "company", "branch", "customer", "status", "scheduled_pickup_at"]
    list_filter = ["status", "company", "branch"]
    search_fields = ["job_no", "customer__name"]
    inlines = [JobChargeInline, JobCommunicationInline]


@admin.register(Dispatch)
class DispatchAdmin(admin.ModelAdmin):
    list_display = ["id", "job", "vehicle", "driver", "status", "is_active", "planned_departure_at"]
    list_filter = ["status", "is_active"]
    search_fields = ["job__job_no", "vehicle__unit_no", "driver__full_name"]


class TripReadingInline(admin.TabularInline):
    model = TripReading
    extra = 0


class TripEventInline(admin.TabularInline):
    model = TripEvent
    extra = 0


@admin.register(Trip)
class TripAdmin(admin.ModelAdmin):
    list_display = ["trip_no", "company", "branch", "vehicle", "driver", "status", "distance_km"]
    list_filter = ["status", "company", "branch"]
    search_fields = ["trip_no", "vehicle__unit_no", "driver__full_name"]
    inlines = [TripReadingInline, TripEventInline]


@admin.register(OperationException)
class OperationExceptionAdmin(admin.ModelAdmin):
    list_display = ["id", "company", "branch", "exception_type", "source_module", "status", "detected_at"]
    list_filter = ["exception_type", "source_module", "status", "company"]
    search_fields = ["id", "resolution_note"]
