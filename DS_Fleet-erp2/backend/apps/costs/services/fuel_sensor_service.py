from datetime import datetime, timedelta
from decimal import Decimal
from typing import Any
import uuid
from django.db import IntegrityError, transaction
from django.utils import timezone
from apps.platform.models import IntegrationEvent
from apps.platform.services.notification_service import notify_role
from apps.platform.services.settings_service import get_setting
from apps.operations.services.exception_service import raise_exception
from apps.masterdata.models import Vehicle
from apps.costs.models import (
    FuelSensorReading,
    FuelSensorReadingType,
    FuelStatus,
    FuelTransaction,
)
from apps.costs.services.fuel_service import check_fuel_anomalies


def ingest_fuel_sensor(
    company_id: uuid.UUID,
    points: list[dict],
    user: Any = None,
) -> dict:
    """
    Ingests a batch of fuel sensor readings for a company.
    - Dedupes on (vehicle_id, recorded_at, reading_type)
    - Raises 'fuel_drain' exception and notification on any 'drain' reading
    - Triggers check_fuel_anomalies on matching fuel transactions on 'refuel' readings
    - Logs exactly one IntegrationEvent row for the batch
    """
    accepted = 0
    duplicates = 0
    rejected = 0

    s_sensor_window = get_setting("fuel_sensor_window_minutes", company_id=company_id)
    sensor_window_minutes = int(s_sensor_window) if s_sensor_window is not None else 120
    sensor_window = timedelta(minutes=sensor_window_minutes)

    user_id = getattr(user, "id", user)
    error_msg = None
    integration_status = "success"

    # Pre-cache vehicles for company
    vehicles = {
        v.id: v
        for v in Vehicle.objects.filter(company_id=company_id, deleted_at__isnull=True)
    }

    try:
        for pt in points:
            veh_id = pt.get("vehicle_id")
            if isinstance(veh_id, str):
                try:
                    veh_id = uuid.UUID(veh_id)
                except ValueError:
                    veh_id = None

            vehicle = vehicles.get(veh_id)
            reading_type = pt.get("reading_type")
            recorded_at = pt.get("recorded_at")

            if (
                not vehicle
                or reading_type not in FuelSensorReadingType.values
                or not recorded_at
            ):
                rejected += 1
                continue

            if isinstance(recorded_at, str):
                recorded_at = datetime.fromisoformat(recorded_at)
            if timezone.is_naive(recorded_at):
                recorded_at = timezone.make_aware(recorded_at)

            fuel_level = pt.get("fuel_level_litres")
            qty = pt.get("quantity_litres")
            lat = pt.get("latitude")
            lon = pt.get("longitude")

            try:
                with transaction.atomic():
                    reading = FuelSensorReading.objects.create(
                        vehicle=vehicle,
                        recorded_at=recorded_at,
                        reading_type=reading_type,
                        fuel_level_litres=Decimal(str(fuel_level)) if fuel_level is not None else None,
                        quantity_litres=Decimal(str(qty)) if qty is not None else None,
                        latitude=Decimal(str(lat)) if lat is not None else None,
                        longitude=Decimal(str(lon)) if lon is not None else None,
                        created_by=user_id,
                        updated_by=user_id,
                    )
                accepted += 1
            except IntegrityError:
                duplicates += 1
                continue

            # Process drain
            if reading_type == FuelSensorReadingType.DRAIN:
                raise_exception(
                    company_id=company_id,
                    branch_id=vehicle.home_branch_id,
                    exception_type="fuel_drain",
                    source_module="fuel",
                    vehicle_id=vehicle.id,
                    source_entity_type="fuel_sensor_reading",
                    source_entity_id=reading.id,
                )
                notify_role(
                    alert_type_code="fuel_anomaly",
                    company_id=company_id,
                    branch_id=vehicle.home_branch_id,
                    title=f"Fuel Drain Alert: {vehicle.unit_no}",
                    message=f"Fuel drain detected on vehicle {vehicle.unit_no} ({qty or 0} L).",
                    entity_type="fuel_sensor_readings",
                    entity_id=reading.id,
                )

            # Process refuel
            elif reading_type == FuelSensorReadingType.REFUEL:
                nearby_txs = FuelTransaction.objects.filter(
                    vehicle_id=vehicle.id,
                    transacted_at__gte=recorded_at - sensor_window,
                    transacted_at__lte=recorded_at + sensor_window,
                ).exclude(status=FuelStatus.REJECTED)

                for ft in nearby_txs:
                    check_fuel_anomalies(ft)

    except Exception as exc:
        integration_status = "failed"
        error_msg = str(exc)
        raise
    finally:
        status_msg = error_msg or f"accepted: {accepted}, duplicates: {duplicates}, rejected: {rejected}"
        IntegrationEvent.objects.create(
            company_id=company_id,
            integration="fuel",
            direction="in",
            event_type="fuel_sensor_batch",
            status=integration_status,
            error_message=status_msg,
        )

    return {"accepted": accepted, "duplicates": duplicates, "rejected": rejected}
