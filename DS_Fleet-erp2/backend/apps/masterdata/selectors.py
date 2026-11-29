import datetime
import uuid
from django.db import models
from django.utils import timezone
from apps.masterdata.models import (
    Contract,
    Driver,
    DriverAssignment,
    RateCard,
    Vehicle,
    VehicleAttachment,
)


def list_active_vehicles(company_id: uuid.UUID, branch_id: uuid.UUID | None = None):
    qs = Vehicle.objects.filter(company_id=company_id, deleted_at__isnull=True).exclude(
        current_status="disposed"
    )
    if branch_id:
        qs = qs.filter(home_branch_id=branch_id)
    return qs.select_related("vehicle_type", "home_branch", "tracker_device")


def list_available_prime_movers(company_id: uuid.UUID, branch_id: uuid.UUID | None = None):
    return list_active_vehicles(company_id, branch_id).filter(
        vehicle_type__category="prime_mover",
        current_status="available",
    )


def list_available_trailers(company_id: uuid.UUID, branch_id: uuid.UUID | None = None):
    attached_trailer_ids = VehicleAttachment.objects.filter(
        detached_at__isnull=True
    ).values_list("trailer_id", flat=True)

    qs = list_active_vehicles(company_id, branch_id).filter(
        vehicle_type__category="trailer"
    ).exclude(id__in=attached_trailer_ids)
    return qs


def get_vehicle_current_attachment(vehicle_id: uuid.UUID) -> VehicleAttachment | None:
    return (
        VehicleAttachment.objects.filter(
            detached_at__isnull=True,
        )
        .filter(models.Q(prime_mover_id=vehicle_id) | models.Q(trailer_id=vehicle_id))
        .select_related("prime_mover", "trailer")
        .first()
    )


def list_active_drivers(company_id: uuid.UUID, branch_id: uuid.UUID | None = None):
    qs = Driver.objects.filter(company_id=company_id, status="active", deleted_at__isnull=True)
    if branch_id:
        qs = qs.filter(home_branch_id=branch_id)
    return qs.select_related("home_branch")


def get_driver_current_assignment(driver_id: uuid.UUID) -> DriverAssignment | None:
    return (
        DriverAssignment.objects.filter(driver_id=driver_id, assigned_to__isnull=True)
        .select_related("vehicle")
        .first()
    )


def get_active_contract(customer_id: uuid.UUID, date: datetime.date | None = None) -> Contract | None:
    if date is None:
        date = timezone.now().date()
    return (
        Contract.objects.filter(
            customer_id=customer_id,
            status="active",
            start_date__lte=date,
        )
        .filter(models.Q(end_date__isnull=True) | models.Q(end_date__gte=date))
        .order_by("-start_date")
        .first()
    )


def get_active_rate_card(contract_id: uuid.UUID, date: datetime.date | None = None) -> RateCard | None:
    if date is None:
        date = timezone.now().date()
    return (
        RateCard.objects.filter(
            contract_id=contract_id,
            status="active",
            valid_from__lte=date,
        )
        .filter(models.Q(valid_to__isnull=True) | models.Q(valid_to__gte=date))
        .prefetch_related("lines", "lines__route", "lines__vehicle_type")
        .order_by("-valid_from")
        .first()
    )
