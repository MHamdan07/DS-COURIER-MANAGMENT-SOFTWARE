from decimal import Decimal
import factory
from django.utils import timezone

from apps.masterdata.tests.factories import (
    BranchFactory,
    CompanyFactory,
    LocationFactory,
    RouteFactory,
    TrackerDeviceFactory,
    VehicleFactory,
)
from apps.operations.tests.factories import TripFactory
from apps.tracking.models import (
    DeviceStatus,
    Geofence,
    GeofenceEvent,
    RouteCorridorPoint,
    TelemetryPoint,
)


class DeviceStatusFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = DeviceStatus

    tracker_device = factory.SubFactory(TrackerDeviceFactory)
    vehicle = factory.LazyAttribute(lambda o: getattr(o.tracker_device, "vehicle", None) or VehicleFactory(company=o.tracker_device.company))
    last_communication_at = factory.LazyFunction(timezone.now)
    movement_status = "stopped"
    ignition_on = False
    engine_status = "off"
    speed_kmh = Decimal("0.0")
    device_health = "ok"
    is_offline = False


class TelemetryPointFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = TelemetryPoint

    tracker_device = factory.SubFactory(TrackerDeviceFactory)
    vehicle = factory.LazyAttribute(lambda o: getattr(o.tracker_device, "vehicle", None) or VehicleFactory(company=o.tracker_device.company))
    recorded_at = factory.LazyFunction(timezone.now)
    received_at = factory.LazyFunction(timezone.now)
    latitude = Decimal("25.204800")
    longitude = Decimal("55.270800")
    speed_kmh = Decimal("60.0")
    ignition_on = True
    movement_status = "moving"


class GeofenceFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = Geofence

    company = factory.SubFactory(CompanyFactory)
    name = factory.Sequence(lambda n: f"Geofence-{n}")
    shape_type = "circle"
    center_latitude = Decimal("25.204800")
    center_longitude = Decimal("55.270800")
    radius_m = 500
    status = "active"


class GeofenceEventFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = GeofenceEvent

    geofence = factory.SubFactory(GeofenceFactory)
    vehicle = factory.SubFactory(VehicleFactory)
    event_type = "enter"
    occurred_at = factory.LazyFunction(timezone.now)
    latitude = Decimal("25.204800")
    longitude = Decimal("55.270800")


class RouteCorridorPointFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = RouteCorridorPoint

    route = factory.SubFactory(RouteFactory)
    sequence_no = factory.Sequence(lambda n: n + 1)
    latitude = Decimal("25.204800")
    longitude = Decimal("55.270800")
    corridor_width_m = 1000
