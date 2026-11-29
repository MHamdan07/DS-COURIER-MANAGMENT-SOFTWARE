from django.db import models
from django.utils import timezone
from core.models import BaseModel
from apps.platform.models import Branch, Company, User
from apps.masterdata.models import Driver, Location, Route, Vehicle
from .dispatch import Dispatch
from .job import Job


class TripStatus(models.TextChoices):
    CREATED = "created", "Created"
    DISPATCHED = "dispatched", "Dispatched"
    STARTED = "started", "Started"
    IN_TRANSIT = "in_transit", "In Transit"
    ARRIVED = "arrived", "Arrived"
    DELIVERED = "delivered", "Delivered"
    RETURN_CLOSED = "return_closed", "Return Closed"
    VERIFIED = "verified", "Verified"
    FINANCIALLY_CLOSED = "financially_closed", "Financially Closed"


class TripReadingType(models.TextChoices):
    START_ODOMETER = "start_odometer", "Start Odometer"
    END_ODOMETER = "end_odometer", "End Odometer"
    FUEL_LEVEL = "fuel_level", "Fuel Level"


class ReadingSource(models.TextChoices):
    MANUAL = "manual", "Manual"
    TRACKER = "tracker", "Tracker"
    FUEL_SYSTEM = "fuel_system", "Fuel System"
    DRIVER_APP = "driver_app", "Driver App"


class TripEventType(models.TextChoices):
    STATUS_CHANGE = "status_change", "Status Change"
    GEOFENCE = "geofence", "Geofence"
    NOTE = "note", "Note"


class TripEventSource(models.TextChoices):
    MANUAL = "manual", "Manual"
    TRACKER = "tracker", "Tracker"
    SYSTEM = "system", "System"


OPEN_TRIP_STATUSES = [
    TripStatus.CREATED,
    TripStatus.DISPATCHED,
    TripStatus.STARTED,
    TripStatus.IN_TRANSIT,
    TripStatus.ARRIVED,
    TripStatus.DELIVERED,
]


class Trip(BaseModel):
    company = models.ForeignKey(
        Company,
        on_delete=models.RESTRICT,
        db_column="company_id",
        related_name="trips",
    )
    branch = models.ForeignKey(
        Branch,
        on_delete=models.RESTRICT,
        db_column="branch_id",
        related_name="trips",
    )
    trip_no = models.CharField(max_length=50)
    job = models.ForeignKey(
        Job,
        on_delete=models.RESTRICT,
        db_column="job_id",
        related_name="trips",
    )
    dispatch = models.OneToOneField(
        Dispatch,
        on_delete=models.RESTRICT,
        db_column="dispatch_id",
        related_name="trip",
    )
    vehicle = models.ForeignKey(
        Vehicle,
        on_delete=models.RESTRICT,
        db_column="vehicle_id",
        related_name="trips",
    )
    trailer = models.ForeignKey(
        Vehicle,
        on_delete=models.RESTRICT,
        null=True,
        blank=True,
        db_column="trailer_id",
        related_name="trailer_trips",
    )
    driver = models.ForeignKey(
        Driver,
        on_delete=models.RESTRICT,
        null=True,
        blank=True,
        db_column="driver_id",
        related_name="trips",
    )
    route = models.ForeignKey(
        Route,
        on_delete=models.RESTRICT,
        null=True,
        blank=True,
        db_column="route_id",
        related_name="trips",
    )
    status = models.CharField(
        max_length=25,
        choices=TripStatus.choices,
        default=TripStatus.CREATED,
    )
    start_at = models.DateTimeField(null=True, blank=True)
    arrived_at = models.DateTimeField(null=True, blank=True)
    delivered_at = models.DateTimeField(null=True, blank=True)
    end_at = models.DateTimeField(null=True, blank=True)
    start_location = models.ForeignKey(
        Location,
        on_delete=models.RESTRICT,
        null=True,
        blank=True,
        db_column="start_location_id",
        related_name="trip_starts",
    )
    end_location = models.ForeignKey(
        Location,
        on_delete=models.RESTRICT,
        null=True,
        blank=True,
        db_column="end_location_id",
        related_name="trip_ends",
    )
    start_odometer_km = models.DecimalField(
        max_digits=12,
        decimal_places=1,
        null=True,
        blank=True,
    )
    end_odometer_km = models.DecimalField(
        max_digits=12,
        decimal_places=1,
        null=True,
        blank=True,
    )
    distance_km = models.DecimalField(
        max_digits=12,
        decimal_places=1,
        null=True,
        blank=True,
    )
    tracker_distance_km = models.DecimalField(
        max_digits=12,
        decimal_places=1,
        null=True,
        blank=True,
    )
    verified_by = models.ForeignKey(
        User,
        on_delete=models.RESTRICT,
        null=True,
        blank=True,
        db_column="verified_by",
        related_name="verified_trips",
    )
    verified_at = models.DateTimeField(null=True, blank=True)
    financially_closed_at = models.DateTimeField(null=True, blank=True)
    notes = models.TextField(null=True, blank=True)

    class Meta:
        db_table = "trips"
        constraints = [
            models.UniqueConstraint(
                fields=["company", "trip_no"],
                name="uq_trips_company_no",
            ),
            models.CheckConstraint(
                condition=models.Q(end_odometer_km__isnull=True)
                | models.Q(start_odometer_km__isnull=True)
                | models.Q(end_odometer_km__gte=models.F("start_odometer_km")),
                name="chk_trips_odometer",
            ),
            models.UniqueConstraint(
                fields=["vehicle"],
                condition=models.Q(status__in=OPEN_TRIP_STATUSES),
                name="uq_trips_open_vehicle",
            ),
            models.UniqueConstraint(
                fields=["driver"],
                condition=models.Q(
                    driver__isnull=False,
                    status__in=OPEN_TRIP_STATUSES,
                ),
                name="uq_trips_open_driver",
            ),
        ]

    def save(self, *args, **kwargs):
        if self.start_odometer_km is not None and self.end_odometer_km is not None:
            self.distance_km = self.end_odometer_km - self.start_odometer_km
        super().save(*args, **kwargs)

    def __str__(self):
        return f"Trip {self.trip_no} ({self.status})"


class TripReading(BaseModel):
    trip = models.ForeignKey(
        Trip,
        on_delete=models.RESTRICT,
        db_column="trip_id",
        related_name="readings",
    )
    reading_type = models.CharField(
        max_length=20,
        choices=TripReadingType.choices,
    )
    value = models.DecimalField(max_digits=12, decimal_places=3)
    source = models.CharField(
        max_length=20,
        choices=ReadingSource.choices,
    )
    captured_at = models.DateTimeField(default=timezone.now)
    captured_by = models.ForeignKey(
        User,
        on_delete=models.RESTRICT,
        null=True,
        blank=True,
        db_column="captured_by",
        related_name="captured_trip_readings",
    )
    is_accepted = models.BooleanField(default=True)
    override_reason = models.TextField(null=True, blank=True)

    class Meta:
        db_table = "trip_readings"
        constraints = [
            models.CheckConstraint(
                condition=models.Q(value__gte=0),
                name="chk_trip_readings_value",
            ),
            models.UniqueConstraint(
                fields=["trip", "reading_type"],
                condition=models.Q(is_accepted=True),
                name="uq_trip_readings_accepted",
            ),
        ]

    def __str__(self):
        return f"{self.trip.trip_no} {self.reading_type}: {self.value}"


class TripEvent(BaseModel):
    trip = models.ForeignKey(
        Trip,
        on_delete=models.RESTRICT,
        db_column="trip_id",
        related_name="events",
    )
    event_type = models.CharField(
        max_length=20,
        choices=TripEventType.choices,
    )
    from_status = models.CharField(max_length=25, null=True, blank=True)
    to_status = models.CharField(max_length=25, null=True, blank=True)
    occurred_at = models.DateTimeField(default=timezone.now)
    source = models.CharField(
        max_length=20,
        choices=TripEventSource.choices,
        default=TripEventSource.MANUAL,
    )
    recorded_by = models.ForeignKey(
        User,
        on_delete=models.RESTRICT,
        null=True,
        blank=True,
        db_column="recorded_by",
        related_name="recorded_trip_events",
    )

    class Meta:
        db_table = "trip_events"

    def __str__(self):
        return f"{self.trip.trip_no} {self.event_type} ({self.from_status} -> {self.to_status})"
