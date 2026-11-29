"""
Telemetry ingest service.

ingest_telemetry(company_id, points: list[dict]) -> dict
  Batch-processes GPS telemetry from IoT tracker devices for a given company.
  Returns {accepted, duplicates, rejected}.

Per-point rules (from backup file 19):
  - Find active TrackerDevice by device_id string → reject if not found / not active.
  - Duplicate (tracker_device_id, recorded_at) → skip, count as duplicate.
  - Must have an attached vehicle → reject if none.
  - trip_id = vehicle's current open trip (status in OPEN_TRIP_STATUSES).
  - Create TelemetryPoint.
  - Upsert DeviceStatus: only update if recorded_at is NEWER than last_communication_at.
    - movement_status / speed / ignition / engine_status / last_communication_at / is_offline=False.
    - idle_since: set to recorded_at when transitioning TO idle; clear when not idle.
  - Update Vehicle.last_latitude/longitude/last_location_at only if recorded_at is newer.
    Uses queryset.update() so the audit trigger's noise-suppression path fires (not ORM save).
  - Call check_geofences.
  - tracker_distance_km is NOT recomputed here (done only in run_tracking_checks).
  - One IntegrationEvent row per batch (success or failed).
"""
import uuid
from datetime import datetime
from typing import Any

from django.db import transaction
from django.utils import timezone

from apps.masterdata.models import TrackerDevice, Vehicle
from apps.operations.models import Trip
from apps.operations.models.trip import OPEN_TRIP_STATUSES
from apps.platform.models import IntegrationEvent
from apps.tracking.models import DeviceStatus, TelemetryPoint
from apps.tracking.services.geofence_service import check_geofences


def ingest_telemetry(company_id: uuid.UUID, points: list[dict]) -> dict:
    """
    Batch ingest of telemetry points for a company.

    Each dict in ``points`` must contain:
      device_id (str), recorded_at (datetime or ISO str),
      latitude (float), longitude (float),
      and optionally: speed_kmh, ignition_on, engine_status, movement_status.

    Returns:
      {"accepted": int, "duplicates": int, "rejected": int}
    """
    accepted = 0
    duplicates = 0
    rejected = 0

    integration_status = "success"
    error_msg = None

    try:
        with transaction.atomic():
            # Load all active devices for company keyed by device_id string
            active_devices = {
                td.device_id: td
                for td in TrackerDevice.objects.filter(
                    company_id=company_id, status="active"
                ).select_related("vehicle")
            }

            # Pre-load existing duplicate check set for this batch
            # (device_id, recorded_at pairs to check against DB)
            # We'll check per-point inside the loop.

            for raw in points:
                dev_str = raw.get("device_id", "")
                device = active_devices.get(dev_str)
                if device is None:
                    rejected += 1
                    continue

                # Resolve recorded_at
                recorded_at = raw.get("recorded_at")
                if isinstance(recorded_at, str):
                    try:
                        recorded_at = datetime.fromisoformat(recorded_at)
                    except ValueError:
                        rejected += 1
                        continue
                if recorded_at is None:
                    rejected += 1
                    continue
                # Ensure timezone-aware
                if not recorded_at.tzinfo:
                    recorded_at = recorded_at.replace(tzinfo=timezone.utc)

                # Resolve vehicle from OneToOne reverse relation
                try:
                    vehicle = device.vehicle  # reverse of OneToOneField
                except Vehicle.DoesNotExist:
                    vehicle = None
                if vehicle is None or getattr(vehicle, "deleted_at", None) is not None:
                    rejected += 1
                    continue

                # Check duplicate
                if TelemetryPoint.objects.filter(
                    tracker_device=device, recorded_at=recorded_at
                ).exists():
                    duplicates += 1
                    continue

                lat = float(raw.get("latitude", 0))
                lon = float(raw.get("longitude", 0))
                speed_kmh = raw.get("speed_kmh")
                ignition_on = raw.get("ignition_on")
                engine_status = raw.get("engine_status")
                movement_status = raw.get("movement_status", "unknown")

                # Find open trip for the vehicle
                trip = (
                    Trip.objects.filter(
                        vehicle=vehicle,
                        status__in=OPEN_TRIP_STATUSES,
                    )
                    .first()
                )

                # Create TelemetryPoint
                TelemetryPoint.objects.create(
                    tracker_device=device,
                    vehicle=vehicle,
                    trip=trip,
                    recorded_at=recorded_at,
                    received_at=timezone.now(),
                    latitude=lat,
                    longitude=lon,
                    speed_kmh=speed_kmh,
                    ignition_on=ignition_on,
                    engine_status=engine_status,
                    movement_status=movement_status,
                )

                # Upsert DeviceStatus
                _upsert_device_status(device, vehicle, recorded_at, movement_status,
                                      speed_kmh, ignition_on, engine_status)

                # Update Vehicle last location — only if newer
                # Use queryset.update() so the patched audit_row_change() can suppress
                # the audit row (it's still called by the trigger but returns NULL).
                Vehicle.objects.filter(
                    id=vehicle.id,
                ).filter(
                    # Only update if this point is newer (or no prior location)
                    **_newer_than_filter(vehicle, recorded_at)
                ).update(
                    last_latitude=lat,
                    last_longitude=lon,
                    last_location_at=recorded_at,
                    updated_at=timezone.now(),
                )

                # Geofence check
                check_geofences(vehicle, lat, lon, recorded_at, trip=trip)

                accepted += 1

    except Exception as exc:
        integration_status = "failed"
        error_msg = str(exc)
        raise

    finally:
        # One IntegrationEvent per batch
        IntegrationEvent.objects.create(
            company_id=company_id,
            integration="tracker",
            direction="in",
            event_type="telemetry_ingest",
            status=integration_status,
            error_message=error_msg,
            occurred_at=timezone.now(),
        )

    return {"accepted": accepted, "duplicates": duplicates, "rejected": rejected}


def _newer_than_filter(vehicle: Any, recorded_at: datetime) -> dict:
    """
    Returns a queryset filter dict that matches only when the new point's
    recorded_at is strictly newer than the vehicle's last_location_at.
    If last_location_at is None, always matches.
    """
    if vehicle.last_location_at is None:
        return {}
    return {"last_location_at__lt": recorded_at}


def _upsert_device_status(
    device, vehicle, recorded_at, movement_status, speed_kmh, ignition_on, engine_status
):
    """
    Create or update DeviceStatus for the device.
    Only advances last_communication_at if the point is newer.
    Handles idle_since: set on entry to 'idle', cleared on exit.
    """
    now = timezone.now()
    try:
        ds = DeviceStatus.objects.get(tracker_device=device)
    except DeviceStatus.DoesNotExist:
        ds = None

    prev_movement = ds.movement_status if ds else "unknown"
    prev_last_comm = ds.last_communication_at if ds else None
    prev_idle_since = ds.idle_since if ds else None

    is_newer = prev_last_comm is None or recorded_at > prev_last_comm

    # idle_since logic
    if movement_status == "idle":
        if prev_movement != "idle":
            idle_since = recorded_at  # transition to idle
        else:
            idle_since = prev_idle_since  # already idle, keep original
    else:
        idle_since = None  # clear when not idle

    if ds is None:
        DeviceStatus.objects.create(
            tracker_device=device,
            vehicle=vehicle,
            last_communication_at=recorded_at,
            movement_status=movement_status or "unknown",
            speed_kmh=speed_kmh,
            ignition_on=ignition_on,
            engine_status=engine_status or "unknown",
            is_offline=False,
            idle_since=idle_since,
            vehicle_status=vehicle.current_status if vehicle else None,
            updated_at=now,
        )
    else:
        update_fields = {
            "vehicle": vehicle,
            "is_offline": False,
            "movement_status": movement_status or ds.movement_status,
            "engine_status": engine_status or ds.engine_status,
            "idle_since": idle_since,
            "vehicle_status": vehicle.current_status if vehicle else ds.vehicle_status,
            "updated_at": now,
        }
        if is_newer:
            update_fields["last_communication_at"] = recorded_at
            update_fields["speed_kmh"] = speed_kmh
            update_fields["ignition_on"] = ignition_on

        for attr, val in update_fields.items():
            setattr(ds, attr, val)
        ds.save(update_fields=list(update_fields.keys()))
