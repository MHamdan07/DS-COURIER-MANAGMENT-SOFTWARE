from django.db import models
from django.utils import timezone
from core.models import BaseModel


MOVEMENT_STATUS_CHOICES = [
    ("moving", "Moving"),
    ("idle", "Idle"),
    ("stopped", "Stopped"),
    ("unknown", "Unknown"),
]

ENGINE_STATUS_CHOICES = [
    ("on", "On"),
    ("off", "Off"),
    ("unknown", "Unknown"),
]

DEVICE_HEALTH_CHOICES = [
    ("ok", "OK"),
    ("warning", "Warning"),
    ("fault", "Fault"),
    ("unknown", "Unknown"),
]

GEOFENCE_SHAPE_CHOICES = [
    ("circle", "Circle"),
    ("polygon", "Polygon"),
]

GEOFENCE_STATUS_CHOICES = [
    ("active", "Active"),
    ("inactive", "Inactive"),
]

GEOFENCE_EVENT_TYPE_CHOICES = [
    ("enter", "Enter"),
    ("exit", "Exit"),
]


class DeviceStatus(BaseModel):
    """
    Real-time status snapshot for a tracker device / vehicle pair.
    Updated by ingest_telemetry; no audit trigger (high-frequency writes).
    """

    tracker_device = models.OneToOneField(
        "masterdata.TrackerDevice",
        on_delete=models.RESTRICT,
        db_column="tracker_device_id",
        related_name="device_status",
    )
    vehicle = models.ForeignKey(
        "masterdata.Vehicle",
        on_delete=models.RESTRICT,
        null=True,
        blank=True,
        db_column="vehicle_id",
        related_name="device_statuses",
    )
    last_communication_at = models.DateTimeField(null=True, blank=True)
    vehicle_status = models.CharField(max_length=100, null=True, blank=True)
    movement_status = models.CharField(
        max_length=20,
        choices=MOVEMENT_STATUS_CHOICES,
        default="unknown",
    )
    ignition_on = models.BooleanField(null=True, blank=True)
    engine_status = models.CharField(
        max_length=20,
        choices=ENGINE_STATUS_CHOICES,
        default="unknown",
    )
    speed_kmh = models.DecimalField(max_digits=6, decimal_places=1, null=True, blank=True)
    device_health = models.CharField(
        max_length=20,
        choices=DEVICE_HEALTH_CHOICES,
        default="unknown",
    )
    is_offline = models.BooleanField(default=False)
    idle_since = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "device_status"
        indexes = [
            models.Index(fields=["vehicle"], name="idx_device_status_vehicle"),
            models.Index(fields=["is_offline"], name="idx_device_status_offline"),
        ]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(speed_kmh__isnull=True) | models.Q(speed_kmh__gte=0),
                name="chk_device_status_speed",
            ),
        ]

    def __str__(self):
        return f"DeviceStatus({self.tracker_device_id}) movement={self.movement_status}"


class TelemetryPoint(BaseModel):
    """
    Append-only GPS telemetry point from a tracker device.
    No audit trigger (high-volume).
    """

    tracker_device = models.ForeignKey(
        "masterdata.TrackerDevice",
        on_delete=models.RESTRICT,
        db_column="tracker_device_id",
        related_name="telemetry_points",
    )
    vehicle = models.ForeignKey(
        "masterdata.Vehicle",
        on_delete=models.RESTRICT,
        db_column="vehicle_id",
        related_name="telemetry_points",
    )
    trip = models.ForeignKey(
        "operations.Trip",
        on_delete=models.RESTRICT,
        null=True,
        blank=True,
        db_column="trip_id",
        related_name="telemetry_points",
    )
    recorded_at = models.DateTimeField()
    received_at = models.DateTimeField(default=timezone.now)
    latitude = models.DecimalField(max_digits=9, decimal_places=6)
    longitude = models.DecimalField(max_digits=9, decimal_places=6)
    speed_kmh = models.DecimalField(max_digits=6, decimal_places=1, null=True, blank=True)
    ignition_on = models.BooleanField(null=True, blank=True)
    engine_status = models.CharField(max_length=20, null=True, blank=True)
    movement_status = models.CharField(max_length=20, null=True, blank=True)

    class Meta:
        db_table = "telemetry_points"
        constraints = [
            models.UniqueConstraint(
                fields=["tracker_device", "recorded_at"],
                name="uq_telemetry_device_recorded_at",
            ),
        ]
        indexes = [
            models.Index(
                fields=["vehicle", "-recorded_at"],
                name="idx_telemetry_vehicle_recorded",
            ),
            models.Index(fields=["tracker_device"], name="idx_telemetry_device"),
        ]

    def __str__(self):
        return f"TelemetryPoint({self.tracker_device_id}, {self.recorded_at})"


class Geofence(BaseModel):
    """
    Company-scoped geofence — circle or polygon.
    Audit trigger attached.
    """

    company = models.ForeignKey(
        "platform.Company",
        on_delete=models.RESTRICT,
        db_column="company_id",
        related_name="geofences",
    )
    name = models.CharField(max_length=255)
    location = models.ForeignKey(
        "masterdata.Location",
        on_delete=models.RESTRICT,
        null=True,
        blank=True,
        db_column="location_id",
        related_name="geofences",
    )
    shape_type = models.CharField(max_length=20, choices=GEOFENCE_SHAPE_CHOICES)
    center_latitude = models.DecimalField(max_digits=9, decimal_places=6, null=True, blank=True)
    center_longitude = models.DecimalField(max_digits=9, decimal_places=6, null=True, blank=True)
    radius_m = models.IntegerField(null=True, blank=True)
    polygon_coordinates = models.JSONField(null=True, blank=True)
    status = models.CharField(
        max_length=20,
        choices=GEOFENCE_STATUS_CHOICES,
        default="active",
    )

    class Meta:
        db_table = "geofences"
        indexes = [
            models.Index(fields=["company"], name="idx_geofences_company"),
            models.Index(fields=["location"], name="idx_geofences_location"),
            models.Index(fields=["status"], name="idx_geofences_status"),
        ]
        constraints = [
            # Circle: must have center lat/lon and radius
            models.CheckConstraint(
                condition=(
                    ~models.Q(shape_type="circle")
                    | (
                        models.Q(center_latitude__isnull=False)
                        & models.Q(center_longitude__isnull=False)
                        & models.Q(radius_m__isnull=False)
                    )
                ),
                name="chk_geofence_circle_fields",
            ),
            # Polygon: must have polygon_coordinates
            models.CheckConstraint(
                condition=(
                    ~models.Q(shape_type="polygon")
                    | models.Q(polygon_coordinates__isnull=False)
                ),
                name="chk_geofence_polygon_fields",
            ),
            models.CheckConstraint(
                condition=models.Q(radius_m__isnull=True) | models.Q(radius_m__gt=0),
                name="chk_geofence_radius_positive",
            ),
        ]

    def __str__(self):
        return f"Geofence({self.name}, {self.shape_type})"


class GeofenceEvent(BaseModel):
    """
    Vehicle enter/exit event for a geofence.
    No audit trigger (high-volume).
    """

    geofence = models.ForeignKey(
        Geofence,
        on_delete=models.RESTRICT,
        db_column="geofence_id",
        related_name="events",
    )
    vehicle = models.ForeignKey(
        "masterdata.Vehicle",
        on_delete=models.RESTRICT,
        db_column="vehicle_id",
        related_name="geofence_events",
    )
    trip = models.ForeignKey(
        "operations.Trip",
        on_delete=models.RESTRICT,
        null=True,
        blank=True,
        db_column="trip_id",
        related_name="geofence_events",
    )
    event_type = models.CharField(max_length=10, choices=GEOFENCE_EVENT_TYPE_CHOICES)
    occurred_at = models.DateTimeField()
    latitude = models.DecimalField(max_digits=9, decimal_places=6, null=True, blank=True)
    longitude = models.DecimalField(max_digits=9, decimal_places=6, null=True, blank=True)

    class Meta:
        db_table = "geofence_events"
        indexes = [
            models.Index(
                fields=["vehicle", "geofence", "-occurred_at"],
                name="idx_gf_events_veh_gf",
            ),
            models.Index(fields=["geofence"], name="idx_gf_events_geofence"),
        ]

    def __str__(self):
        return f"GeofenceEvent({self.geofence_id}, {self.vehicle_id}, {self.event_type})"


class RouteCorridorPoint(BaseModel):
    """
    Ordered waypoint defining the width corridor for a route.
    Audit trigger attached. DELETE is allowed.
    """

    route = models.ForeignKey(
        "masterdata.Route",
        on_delete=models.RESTRICT,
        db_column="route_id",
        related_name="corridor_points",
    )
    sequence_no = models.IntegerField()
    latitude = models.DecimalField(max_digits=9, decimal_places=6)
    longitude = models.DecimalField(max_digits=9, decimal_places=6)
    corridor_width_m = models.IntegerField(default=1000)

    class Meta:
        db_table = "route_corridor_points"
        constraints = [
            models.UniqueConstraint(
                fields=["route", "sequence_no"],
                name="uq_corridor_route_seq",
            ),
            models.CheckConstraint(
                condition=models.Q(sequence_no__gte=1),
                name="chk_corridor_seq_positive",
            ),
            models.CheckConstraint(
                condition=models.Q(corridor_width_m__gt=0),
                name="chk_corridor_width_positive",
            ),
        ]
        indexes = [
            models.Index(fields=["route"], name="idx_corridor_route"),
        ]
        ordering = ["route", "sequence_no"]

    def __str__(self):
        return f"CorridorPoint(route={self.route_id}, seq={self.sequence_no})"
