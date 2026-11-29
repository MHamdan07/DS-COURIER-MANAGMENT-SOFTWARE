"""
Tracking checks service (run_tracking_checks).

Implements all 7 tracking rules from backup file 20.
Each rule:
  - Reads threshold(s) from get_setting() with global fallback.
  - Calls raise_exception() (idempotent by unique constraint on open exceptions).
  - Rules 1, 2, 5 also call notify_role().
  - Rules 3, 4, 6, 7 only raise exceptions.

tracker_distance_km is only computed here (rules 6 & 7) for trips in
return_closed or verified status whose tracker_distance_km is null.
"""
import datetime
import uuid
from typing import Any

from django.db.models import Q
from django.utils import timezone

from apps.masterdata.models import Vehicle
from apps.operations.models import (
    ExceptionDetectedBy,
    ExceptionSourceModule,
    ExceptionType,
    Trip,
    TripStatus,
)
from apps.operations.services.exception_service import raise_exception
from apps.platform.services.notification_service import notify_role
from apps.platform.services.settings_service import get_setting
from apps.tracking.models import DeviceStatus, RouteCorridorPoint
from apps.tracking.services._haversine import haversine_km, point_to_segment_km
from apps.tracking.services.distance_service import compute_trip_tracker_distance


# Statuses considered "closed" for rules 6 & 7
CLOSED_TRIP_STATUSES = [TripStatus.RETURN_CLOSED, TripStatus.VERIFIED]


def _get_int_setting(key: str, company_id: Any, default: int) -> int:
    val = get_setting(key, company_id=company_id)
    try:
        return int(val)
    except (TypeError, ValueError):
        return default


def run_tracking_checks(company_id: uuid.UUID | None = None) -> dict:
    """
    Run all 7 tracking rules.
    If company_id is given, only check vehicles/trips for that company.
    Returns counts: {rule_name: exceptions_raised}.
    """
    now = timezone.now()
    counts = {
        "tracker_offline": 0,
        "excessive_idling": 0,
        "stationary_after_start": 0,
        "not_at_pickup": 0,
        "route_deviation": 0,
        "km_mismatch": 0,
        "no_movement": 0,
    }

    # --- Rule 1: tracker_offline -----------------------------------------
    offline_minutes = _get_int_setting("offline_minutes", company_id, 30)
    offline_cutoff = now - datetime.timedelta(minutes=offline_minutes)

    ds_qs = DeviceStatus.objects.select_related("vehicle", "tracker_device")
    if company_id:
        ds_qs = ds_qs.filter(tracker_device__company_id=company_id)

    for ds in ds_qs:
        vehicle = ds.vehicle
        if vehicle is None or vehicle.tracker_device_id is None:
            continue
        if company_id is None:
            eff_company_id = ds.tracker_device.company_id
        else:
            eff_company_id = company_id

        is_offline = (
            ds.last_communication_at is None or ds.last_communication_at < offline_cutoff
        )
        if is_offline:
            if not ds.is_offline:
                ds.is_offline = True
                ds.save(update_fields=["is_offline", "updated_at"])

            raise_exception(
                company_id=eff_company_id,
                branch_id=vehicle.home_branch_id,
                exception_type=ExceptionType.TRACKER_OFFLINE,
                source_module=ExceptionSourceModule.TRACKING,
                vehicle_id=vehicle.id,
                detected_by=ExceptionDetectedBy.SYSTEM,
            )
            notify_role(
                alert_type_code="tracker_offline",
                company_id=eff_company_id,
                branch_id=vehicle.home_branch_id,
                title="Tracker Offline",
                message=(
                    f"Vehicle {vehicle.unit_no} tracker has not communicated "
                    f"for over {offline_minutes} minutes."
                ),
                entity_type="vehicles",
                entity_id=vehicle.id,
            )
            counts["tracker_offline"] += 1

    # --- Rule 2: excessive_idling -----------------------------------------
    idle_minutes = _get_int_setting("idle_minutes", company_id, 30)
    idle_cutoff = now - datetime.timedelta(minutes=idle_minutes)

    for ds in ds_qs:
        vehicle = ds.vehicle
        if vehicle is None or vehicle.tracker_device_id is None:
            continue
        if company_id is None:
            eff_company_id = ds.tracker_device.company_id
        else:
            eff_company_id = company_id

        if (
            ds.movement_status == "idle"
            and ds.ignition_on is True
            and ds.idle_since is not None
            and ds.idle_since < idle_cutoff
        ):
            raise_exception(
                company_id=eff_company_id,
                branch_id=vehicle.home_branch_id,
                exception_type=ExceptionType.EXCESSIVE_IDLING,
                source_module=ExceptionSourceModule.TRACKING,
                vehicle_id=vehicle.id,
                detected_by=ExceptionDetectedBy.SYSTEM,
            )
            notify_role(
                alert_type_code="excessive_idling",
                company_id=eff_company_id,
                branch_id=vehicle.home_branch_id,
                title="Excessive Idling",
                message=(
                    f"Vehicle {vehicle.unit_no} has been idling with engine on "
                    f"since {ds.idle_since}."
                ),
                entity_type="vehicles",
                entity_id=vehicle.id,
            )
            counts["excessive_idling"] += 1

    # --- Rules 3, 4, 5: open trips ----------------------------------------
    open_statuses = [
        TripStatus.CREATED,
        TripStatus.DISPATCHED,
        TripStatus.STARTED,
        TripStatus.IN_TRANSIT,
        TripStatus.ARRIVED,
        TripStatus.DELIVERED,
    ]
    open_trip_qs = Trip.objects.select_related(
        "vehicle__home_branch", "job__pickup_location", "route", "company", "branch"
    ).filter(status__in=open_statuses)
    if company_id:
        open_trip_qs = open_trip_qs.filter(company_id=company_id)

    for trip in open_trip_qs:
        vehicle = trip.vehicle
        if vehicle is None or vehicle.tracker_device_id is None:
            continue
        try:
            ds = vehicle.device_statuses.get()
        except Exception:
            ds = None

        eff_company_id = trip.company_id

        # Rule 3: stationary_after_start
        stationary_minutes = _get_int_setting("stationary_minutes", eff_company_id, 30)
        stationary_cutoff = now - datetime.timedelta(minutes=stationary_minutes)

        if trip.status in [TripStatus.STARTED, TripStatus.IN_TRANSIT]:
            if trip.start_at is not None and trip.start_at < stationary_cutoff:
                # Check that tracked distance since start_at < 1 km
                tracker_dist = compute_trip_tracker_distance(trip.id, since_dt=trip.start_at)
                if tracker_dist < 1:
                    raise_exception(
                        company_id=eff_company_id,
                        branch_id=trip.branch_id,
                        exception_type=ExceptionType.STATIONARY_AFTER_START,
                        source_module=ExceptionSourceModule.TRACKING,
                        vehicle_id=vehicle.id,
                        trip_id=trip.id,
                        detected_by=ExceptionDetectedBy.SYSTEM,
                    )
                    counts["stationary_after_start"] += 1

        # Rule 4: not_at_pickup
        if trip.status == TripStatus.DISPATCHED:
            pickup_grace_minutes = _get_int_setting("pickup_grace_minutes", eff_company_id, 60)
            pickup_radius_m = _get_int_setting("pickup_radius_m", eff_company_id, 500)
            job = trip.job

            if (
                job is not None
                and job.scheduled_pickup_at is not None
                and now > job.scheduled_pickup_at + datetime.timedelta(minutes=pickup_grace_minutes)
            ):
                pickup_location = job.pickup_location
                vehicle_lat = vehicle.last_latitude
                vehicle_lon = vehicle.last_longitude

                if vehicle_lat is not None and vehicle_lon is not None and pickup_location is not None:
                    # Check if vehicle is inside a geofence linked to pickup location
                    from apps.tracking.models import Geofence, GeofenceEvent
                    from apps.tracking.services._haversine import haversine_km, point_in_polygon
                    from apps.tracking.services.geofence_service import _is_inside

                    pickup_geofences = Geofence.objects.filter(
                        company_id=eff_company_id,
                        location=pickup_location,
                        status="active",
                    )

                    at_pickup = False
                    if pickup_geofences.exists():
                        for gf in pickup_geofences:
                            if _is_inside(gf, float(vehicle_lat), float(vehicle_lon)):
                                at_pickup = True
                                break
                    else:
                        # No geofence: use pickup_radius_m around pickup location coordinates
                        if pickup_location.latitude is not None and pickup_location.longitude is not None:
                            dist_km = haversine_km(
                                float(vehicle_lat), float(vehicle_lon),
                                float(pickup_location.latitude),
                                float(pickup_location.longitude),
                            )
                            at_pickup = dist_km <= pickup_radius_m / 1000.0
                        else:
                            # skip if location has no coordinates
                            at_pickup = True

                    if not at_pickup:
                        raise_exception(
                            company_id=eff_company_id,
                            branch_id=trip.branch_id,
                            exception_type=ExceptionType.NOT_AT_PICKUP,
                            source_module=ExceptionSourceModule.TRACKING,
                            vehicle_id=vehicle.id,
                            trip_id=trip.id,
                            job_id=job.id,
                            detected_by=ExceptionDetectedBy.SYSTEM,
                        )
                        counts["not_at_pickup"] += 1

        # Rule 5: route_deviation (open trip with route + ≥2 corridor points)
        if trip.route is not None:
            vehicle_lat = vehicle.last_latitude
            vehicle_lon = vehicle.last_longitude

            if vehicle_lat is not None and vehicle_lon is not None:
                corridor_points = list(
                    RouteCorridorPoint.objects.filter(route=trip.route)
                    .order_by("sequence_no")
                    .values_list("latitude", "longitude", "corridor_width_m")
                )
                if len(corridor_points) >= 2:
                    max_width_m = max(cp[2] for cp in corridor_points)
                    min_dist_km = _min_segment_distance(
                        float(vehicle_lat), float(vehicle_lon), corridor_points
                    )

                    if min_dist_km > max_width_m / 1000.0:
                        raise_exception(
                            company_id=eff_company_id,
                            branch_id=trip.branch_id,
                            exception_type=ExceptionType.ROUTE_DEVIATION,
                            source_module=ExceptionSourceModule.TRACKING,
                            vehicle_id=vehicle.id,
                            trip_id=trip.id,
                            detected_by=ExceptionDetectedBy.SYSTEM,
                        )
                        notify_role(
                            alert_type_code="vehicle_off_route",
                            company_id=eff_company_id,
                            branch_id=trip.branch_id,
                            title="Route Deviation",
                            message=(
                                f"Vehicle {vehicle.unit_no} is off route "
                                f"(trip {trip.trip_no})."
                            ),
                            entity_type="trips",
                            entity_id=trip.id,
                        )
                        counts["route_deviation"] += 1

    # --- Rules 6 & 7: closed trips ----------------------------------------
    closed_trip_qs = Trip.objects.select_related(
        "vehicle", "company", "branch"
    ).filter(
        status__in=CLOSED_TRIP_STATUSES,
    )
    if company_id:
        closed_trip_qs = closed_trip_qs.filter(company_id=company_id)

    for trip in closed_trip_qs:
        vehicle = trip.vehicle
        if vehicle is None or vehicle.tracker_device_id is None:
            continue
        eff_company_id = trip.company_id
        min_movement_km = _get_int_setting("min_trip_movement_km", eff_company_id, 1)
        km_mismatch_pct = _get_int_setting("km_mismatch_pct", eff_company_id, 5)

        tracker_km = trip.tracker_distance_km
        if tracker_km is None:
            tracker_km = compute_trip_tracker_distance(trip.id)
            # Persist computed value (suppressed from audit by the patched trigger)
            Trip.objects.filter(id=trip.id).update(
                tracker_distance_km=tracker_km,
                updated_at=timezone.now(),
            )

        # Rule 6: km_mismatch (trips in return_closed or verified with distance_km not null)
        odometer_km = trip.distance_km
        if odometer_km is not None and tracker_km is not None and tracker_km > 0:
            mismatch_pct = abs(float(odometer_km) - float(tracker_km)) / float(tracker_km) * 100
            if mismatch_pct > km_mismatch_pct:
                raise_exception(
                    company_id=eff_company_id,
                    branch_id=trip.branch_id,
                    exception_type=ExceptionType.KM_MISMATCH,
                    source_module=ExceptionSourceModule.TRACKING,
                    vehicle_id=trip.vehicle_id,
                    trip_id=trip.id,
                    detected_by=ExceptionDetectedBy.SYSTEM,
                )
                counts["km_mismatch"] += 1

        # Rule 7: no_movement (trips in return_closed or verified whose tracker_distance_km < min_trip_movement_km)
        if tracker_km is not None and tracker_km < min_movement_km:
            raise_exception(
                company_id=eff_company_id,
                branch_id=trip.branch_id,
                exception_type=ExceptionType.NO_MOVEMENT,
                source_module=ExceptionSourceModule.TRACKING,
                vehicle_id=trip.vehicle_id,
                trip_id=trip.id,
                detected_by=ExceptionDetectedBy.SYSTEM,
            )
            counts["no_movement"] += 1

    return counts


def _min_segment_distance(lat: float, lon: float, corridor_points: list) -> float:
    """
    Minimum distance (km) from point (lat, lon) to any segment of the corridor
    polyline, defined by the ordered list of (lat, lon, width_m) tuples.
    """
    min_dist = float("inf")
    for i in range(len(corridor_points) - 1):
        la, loa = float(corridor_points[i][0]), float(corridor_points[i][1])
        lb, lob = float(corridor_points[i + 1][0]), float(corridor_points[i + 1][1])
        d = point_to_segment_km(lat, lon, la, loa, lb, lob)
        if d < min_dist:
            min_dist = d
    return min_dist
