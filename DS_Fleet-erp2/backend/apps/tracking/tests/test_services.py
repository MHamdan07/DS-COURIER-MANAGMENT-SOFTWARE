import datetime
from decimal import Decimal
import pytest
from django.utils import timezone

from apps.masterdata.models import Location, Route, TrackerDevice, Vehicle
from apps.masterdata.tests.factories import (
    BranchFactory,
    CompanyFactory,
    CustomerFactory,
    DriverFactory,
    LocationFactory,
    RouteFactory,
    TrackerDeviceFactory,
    VehicleFactory,
)
from apps.operations.models import (
    ExceptionStatus,
    ExceptionType,
    Job,
    JobStatus,
    OperationException,
    Trip,
    TripEvent,
    TripEventType,
    TripStatus,
)
from apps.operations.tests.factories import JobFactory, TripFactory
from apps.platform.models import AuditLog, Notification, Role, UserRoleAssignment
from apps.platform.tests.factories import UserFactory
from apps.tracking.models import (
    DeviceStatus,
    Geofence,
    GeofenceEvent,
    RouteCorridorPoint,
    TelemetryPoint,
)
from apps.tracking.services import (
    compute_trip_tracker_distance,
    ingest_telemetry,
    run_tracking_checks,
)
from apps.tracking.services.geofence_service import check_geofences


@pytest.fixture
def setup_tracking_env():
    company = CompanyFactory()
    branch = BranchFactory(company=company)
    device = TrackerDeviceFactory(company=company, device_id="TRACKER-001", status="active")
    vehicle = VehicleFactory(company=company, home_branch=branch, tracker_device=device)

    # Assign users with recipient roles so notifications are delivered
    fleet_role = Role.objects.filter(code="fleet_manager").first()
    if fleet_role:
        u1 = UserFactory()
        UserRoleAssignment.objects.create(
            user=u1, role=fleet_role, company=company, valid_from=timezone.now().date()
        )
    ops_role = Role.objects.filter(code="ops_manager").first()
    if ops_role:
        u2 = UserFactory()
        UserRoleAssignment.objects.create(
            user=u2, role=ops_role, company=company, valid_from=timezone.now().date()
        )

    return {
        "company": company,
        "branch": branch,
        "device": device,
        "vehicle": vehicle,
    }


@pytest.mark.django_db
class TestTelemetryIngest:
    def test_ingest_accepted_count(self, setup_tracking_env):
        env = setup_tracking_env
        now = timezone.now()
        points = [
            {
                "device_id": "TRACKER-001",
                "recorded_at": (now - datetime.timedelta(minutes=10)).isoformat(),
                "latitude": 25.2048,
                "longitude": 55.2708,
                "speed_kmh": 45.0,
                "ignition_on": True,
                "movement_status": "moving",
            },
            {
                "device_id": "TRACKER-001",
                "recorded_at": (now - datetime.timedelta(minutes=5)).isoformat(),
                "latitude": 25.2100,
                "longitude": 55.2750,
                "speed_kmh": 50.0,
                "ignition_on": True,
                "movement_status": "moving",
            },
            {
                "device_id": "TRACKER-001",
                "recorded_at": now.isoformat(),
                "latitude": 25.2150,
                "longitude": 55.2800,
                "speed_kmh": 0.0,
                "ignition_on": True,
                "movement_status": "idle",
            },
        ]
        res = ingest_telemetry(env["company"].id, points)
        assert res["accepted"] == 3
        assert res["duplicates"] == 0
        assert res["rejected"] == 0
        assert TelemetryPoint.objects.filter(tracker_device=env["device"]).count() == 3

    def test_ingest_duplicate_skipped(self, setup_tracking_env):
        env = setup_tracking_env
        t0 = timezone.now() - datetime.timedelta(minutes=5)
        points = [
            {
                "device_id": "TRACKER-001",
                "recorded_at": t0.isoformat(),
                "latitude": 25.2048,
                "longitude": 55.2708,
            },
            {
                "device_id": "TRACKER-001",
                "recorded_at": t0.isoformat(),
                "latitude": 25.2048,
                "longitude": 55.2708,
            },
        ]
        res = ingest_telemetry(env["company"].id, points)
        assert res["accepted"] == 1
        assert res["duplicates"] == 1
        assert res["rejected"] == 0

    def test_ingest_unknown_device_rejected(self, setup_tracking_env):
        env = setup_tracking_env
        points = [
            {
                "device_id": "NON_EXISTENT_DEVICE",
                "recorded_at": timezone.now().isoformat(),
                "latitude": 25.2048,
                "longitude": 55.2708,
            }
        ]
        res = ingest_telemetry(env["company"].id, points)
        assert res["accepted"] == 0
        assert res["duplicates"] == 0
        assert res["rejected"] == 1

    def test_device_status_updated_by_newer_point_only(self, setup_tracking_env):
        env = setup_tracking_env
        now = timezone.now()
        newer_time = now - datetime.timedelta(minutes=2)
        older_time = now - datetime.timedelta(minutes=10)

        # 1. Ingest newer point first
        ingest_telemetry(
            env["company"].id,
            [
                {
                    "device_id": "TRACKER-001",
                    "recorded_at": newer_time.isoformat(),
                    "latitude": 25.2048,
                    "longitude": 55.2708,
                    "speed_kmh": 60.0,
                    "movement_status": "moving",
                }
            ],
        )
        ds = DeviceStatus.objects.get(tracker_device=env["device"])
        assert ds.last_communication_at == newer_time
        assert ds.speed_kmh == Decimal("60.0")

        # 2. Ingest older point with different speed
        ingest_telemetry(
            env["company"].id,
            [
                {
                    "device_id": "TRACKER-001",
                    "recorded_at": older_time.isoformat(),
                    "latitude": 25.2000,
                    "longitude": 55.2700,
                    "speed_kmh": 20.0,
                    "movement_status": "moving",
                }
            ],
        )
        ds.refresh_from_db()
        # Newer time and speed must be preserved
        assert ds.last_communication_at == newer_time
        assert ds.speed_kmh == Decimal("60.0")

    def test_vehicle_location_update_no_audit_log(self, setup_tracking_env):
        env = setup_tracking_env
        # Clean any prior logs
        AuditLog.objects.filter(entity_type="vehicles", entity_id=env["vehicle"].id).delete()

        now = timezone.now()
        ingest_telemetry(
            env["company"].id,
            [
                {
                    "device_id": "TRACKER-001",
                    "recorded_at": now.isoformat(),
                    "latitude": 25.2500,
                    "longitude": 55.3000,
                }
            ],
        )
        env["vehicle"].refresh_from_db()
        assert float(env["vehicle"].last_latitude) == pytest.approx(25.2500)
        # Suppressed by the patched audit_row_change() trigger
        logs = AuditLog.objects.filter(entity_type="vehicles", entity_id=env["vehicle"].id)
        assert logs.count() == 0

    def test_trip_tracker_distance_km_no_audit_log(self, setup_tracking_env):
        env = setup_tracking_env
        trip = TripFactory(
            company=env["company"],
            branch=env["branch"],
            vehicle=env["vehicle"],
            status=TripStatus.VERIFIED,
            distance_km=Decimal("100.0"),
            tracker_distance_km=None,
        )
        # Clean prior logs for trip
        AuditLog.objects.filter(entity_type="trips", entity_id=trip.id).delete()

        # Create two telemetry points for the trip
        t0 = timezone.now() - datetime.timedelta(hours=2)
        TelemetryPoint.objects.create(
            tracker_device=env["device"],
            vehicle=env["vehicle"],
            trip=trip,
            recorded_at=t0,
            latitude=Decimal("25.2000"),
            longitude=Decimal("55.2700"),
        )
        TelemetryPoint.objects.create(
            tracker_device=env["device"],
            vehicle=env["vehicle"],
            trip=trip,
            recorded_at=t0 + datetime.timedelta(hours=1),
            latitude=Decimal("25.3000"),
            longitude=Decimal("55.3700"),
        )

        run_tracking_checks(company_id=env["company"].id)
        trip.refresh_from_db()
        assert trip.tracker_distance_km is not None
        assert trip.tracker_distance_km > 0

        # Updating only tracker_distance_km must NOT produce audit logs
        logs = AuditLog.objects.filter(entity_type="trips", entity_id=trip.id)
        assert logs.count() == 0


@pytest.mark.django_db
class TestGeofences:
    def test_geofence_enter_then_exit(self, setup_tracking_env):
        env = setup_tracking_env
        gf = Geofence.objects.create(
            company=env["company"],
            name="Jebel Ali Port",
            shape_type="circle",
            center_latitude=Decimal("25.0000"),
            center_longitude=Decimal("55.0000"),
            radius_m=1000,
            status="active",
        )
        t1 = timezone.now() - datetime.timedelta(minutes=10)
        t2 = timezone.now() - datetime.timedelta(minutes=5)

        # 1. Point inside circle (center)
        check_geofences(env["vehicle"], 25.0000, 55.0000, t1)
        events = GeofenceEvent.objects.filter(geofence=gf, vehicle=env["vehicle"]).order_by("occurred_at")
        assert events.count() == 1
        assert events.first().event_type == "enter"

        # 2. Point outside circle (far away)
        check_geofences(env["vehicle"], 25.1000, 55.1000, t2)
        events = GeofenceEvent.objects.filter(geofence=gf, vehicle=env["vehicle"]).order_by("occurred_at")
        assert events.count() == 2
        assert events.last().event_type == "exit"

    def test_geofence_circle_no_double_enter(self, setup_tracking_env):
        env = setup_tracking_env
        gf = Geofence.objects.create(
            company=env["company"],
            name="Hub Terminal",
            shape_type="circle",
            center_latitude=Decimal("25.0000"),
            center_longitude=Decimal("55.0000"),
            radius_m=2000,
            status="active",
        )
        t1 = timezone.now() - datetime.timedelta(minutes=10)
        t2 = timezone.now() - datetime.timedelta(minutes=5)

        check_geofences(env["vehicle"], 25.0010, 55.0010, t1)
        check_geofences(env["vehicle"], 25.0020, 55.0020, t2)
        events = GeofenceEvent.objects.filter(geofence=gf, vehicle=env["vehicle"])
        assert events.count() == 1
        assert events.first().event_type == "enter"

    def test_geofence_trip_event_created(self, setup_tracking_env):
        env = setup_tracking_env
        trip = TripFactory(
            company=env["company"],
            branch=env["branch"],
            vehicle=env["vehicle"],
            status=TripStatus.IN_TRANSIT,
        )
        gf = Geofence.objects.create(
            company=env["company"],
            name="Delivery Site",
            shape_type="circle",
            center_latitude=Decimal("25.0000"),
            center_longitude=Decimal("55.0000"),
            radius_m=1000,
            status="active",
        )
        now = timezone.now()
        check_geofences(env["vehicle"], 25.0000, 55.0000, now, trip=trip)

        te = TripEvent.objects.filter(trip=trip, event_type=TripEventType.GEOFENCE).first()
        assert te is not None
        assert te.from_status == TripStatus.IN_TRANSIT
        assert te.to_status == TripStatus.IN_TRANSIT
        assert te.source == "tracker"

    def test_geofence_polygon_check(self, setup_tracking_env):
        env = setup_tracking_env
        # Square polygon around (25.0 to 25.1, 55.0 to 55.1)
        polygon = [
            [25.0, 55.0],
            [25.1, 55.0],
            [25.1, 55.1],
            [25.0, 55.1],
        ]
        gf = Geofence.objects.create(
            company=env["company"],
            name="Zone Polygon",
            shape_type="polygon",
            polygon_coordinates=polygon,
            status="active",
        )
        now = timezone.now()
        # Point inside
        check_geofences(env["vehicle"], 25.05, 55.05, now)
        assert GeofenceEvent.objects.filter(geofence=gf, event_type="enter").count() == 1


@pytest.mark.django_db
class TestTrackingRules:
    def test_rule_tracker_offline(self, setup_tracking_env):
        env = setup_tracking_env
        DeviceStatus.objects.create(
            tracker_device=env["device"],
            vehicle=env["vehicle"],
            last_communication_at=timezone.now() - datetime.timedelta(minutes=90),
            is_offline=False,
        )
        counts = run_tracking_checks(company_id=env["company"].id)
        assert counts["tracker_offline"] == 1
        ds = DeviceStatus.objects.get(tracker_device=env["device"])
        assert ds.is_offline is True
        ex = OperationException.objects.filter(
            vehicle=env["vehicle"], exception_type=ExceptionType.TRACKER_OFFLINE
        ).first()
        assert ex is not None
        assert ex.status == ExceptionStatus.OPEN
        # Check notification
        assert Notification.objects.filter(
            alert_type__code="tracker_offline", entity_id=env["vehicle"].id
        ).exists()

    def test_rule_excessive_idling(self, setup_tracking_env):
        env = setup_tracking_env
        DeviceStatus.objects.create(
            tracker_device=env["device"],
            vehicle=env["vehicle"],
            last_communication_at=timezone.now(),
            movement_status="idle",
            ignition_on=True,
            idle_since=timezone.now() - datetime.timedelta(minutes=60),
            is_offline=False,
        )
        counts = run_tracking_checks(company_id=env["company"].id)
        assert counts["excessive_idling"] == 1
        assert OperationException.objects.filter(
            vehicle=env["vehicle"], exception_type=ExceptionType.EXCESSIVE_IDLING
        ).exists()
        assert Notification.objects.filter(
            alert_type__code="excessive_idling", entity_id=env["vehicle"].id
        ).exists()

    def test_rule_stationary_after_start(self, setup_tracking_env):
        env = setup_tracking_env
        trip = TripFactory(
            company=env["company"],
            branch=env["branch"],
            vehicle=env["vehicle"],
            status=TripStatus.STARTED,
            start_at=timezone.now() - datetime.timedelta(minutes=60),
        )
        # No telemetry points or points < 1 km
        counts = run_tracking_checks(company_id=env["company"].id)
        assert counts["stationary_after_start"] == 1
        assert OperationException.objects.filter(
            trip=trip, exception_type=ExceptionType.STATIONARY_AFTER_START
        ).exists()

    def test_rule_not_at_pickup(self, setup_tracking_env):
        env = setup_tracking_env
        pickup_loc = LocationFactory(
            company=env["company"],
            branch=env["branch"],
            latitude=Decimal("25.2000"),
            longitude=Decimal("55.2700"),
        )
        job = JobFactory(
            company=env["company"],
            branch=env["branch"],
            pickup_location=pickup_loc,
            scheduled_pickup_at=timezone.now() - datetime.timedelta(minutes=90),
            status=JobStatus.ASSIGNED,
        )
        trip = TripFactory(
            company=env["company"],
            branch=env["branch"],
            vehicle=env["vehicle"],
            job=job,
            status=TripStatus.DISPATCHED,
        )
        # Vehicle location far from pickup location
        Vehicle.objects.filter(id=env["vehicle"].id).update(
            last_latitude=Decimal("24.0000"),
            last_longitude=Decimal("54.0000"),
            last_location_at=timezone.now(),
        )
        counts = run_tracking_checks(company_id=env["company"].id)
        assert counts["not_at_pickup"] == 1
        assert OperationException.objects.filter(
            trip=trip, exception_type=ExceptionType.NOT_AT_PICKUP
        ).exists()

    def test_rule_route_deviation(self, setup_tracking_env):
        env = setup_tracking_env
        route = RouteFactory(company=env["company"])
        # Corridor line between (25.0, 55.0) and (25.1, 55.0), width 500m
        RouteCorridorPoint.objects.create(
            route=route, sequence_no=1, latitude=Decimal("25.0000"), longitude=Decimal("55.0000"), corridor_width_m=500
        )
        RouteCorridorPoint.objects.create(
            route=route, sequence_no=2, latitude=Decimal("25.1000"), longitude=Decimal("55.0000"), corridor_width_m=500
        )
        trip = TripFactory(
            company=env["company"],
            branch=env["branch"],
            vehicle=env["vehicle"],
            route=route,
            status=TripStatus.IN_TRANSIT,
        )
        # Vehicle is at (25.05, 55.5) -> about 50 km off route!
        Vehicle.objects.filter(id=env["vehicle"].id).update(
            last_latitude=Decimal("25.0500"),
            last_longitude=Decimal("55.5000"),
            last_location_at=timezone.now(),
        )
        counts = run_tracking_checks(company_id=env["company"].id)
        assert counts["route_deviation"] == 1
        assert OperationException.objects.filter(
            trip=trip, exception_type=ExceptionType.ROUTE_DEVIATION
        ).exists()
        assert Notification.objects.filter(
            alert_type__code="vehicle_off_route", entity_id=trip.id
        ).exists()

    def test_rule_km_mismatch(self, setup_tracking_env):
        env = setup_tracking_env
        trip = TripFactory(
            company=env["company"],
            branch=env["branch"],
            vehicle=env["vehicle"],
            status=TripStatus.VERIFIED,
            distance_km=Decimal("200.0"),
            tracker_distance_km=Decimal("100.0"),  # mismatch = 100% > 5%
        )
        counts = run_tracking_checks(company_id=env["company"].id)
        assert counts["km_mismatch"] == 1
        assert OperationException.objects.filter(
            trip=trip, exception_type=ExceptionType.KM_MISMATCH
        ).exists()

    def test_rule_no_movement(self, setup_tracking_env):
        env = setup_tracking_env
        trip = TripFactory(
            company=env["company"],
            branch=env["branch"],
            vehicle=env["vehicle"],
            status=TripStatus.RETURN_CLOSED,
            tracker_distance_km=Decimal("0.5"),  # < 1 km
        )
        counts = run_tracking_checks(company_id=env["company"].id)
        assert counts["no_movement"] == 1
        assert OperationException.objects.filter(
            trip=trip, exception_type=ExceptionType.NO_MOVEMENT
        ).exists()

    def test_rule_idempotent(self, setup_tracking_env):
        env = setup_tracking_env
        DeviceStatus.objects.create(
            tracker_device=env["device"],
            vehicle=env["vehicle"],
            last_communication_at=timezone.now() - datetime.timedelta(minutes=90),
            is_offline=False,
        )
        # First run raises exception
        run_tracking_checks(company_id=env["company"].id)
        assert OperationException.objects.filter(
            vehicle=env["vehicle"], exception_type=ExceptionType.TRACKER_OFFLINE, status=ExceptionStatus.OPEN
        ).count() == 1

        # Second run should NOT raise a duplicate open exception
        run_tracking_checks(company_id=env["company"].id)
        assert OperationException.objects.filter(
            vehicle=env["vehicle"], exception_type=ExceptionType.TRACKER_OFFLINE, status=ExceptionStatus.OPEN
        ).count() == 1
