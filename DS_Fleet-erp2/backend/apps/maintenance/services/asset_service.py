import datetime
from decimal import Decimal
import uuid
from django.db import transaction
from django.db.models import Q, Sum
from core.exceptions import BusinessRuleViolation, NotFoundError
from apps.platform.models import FinancialPeriod
from apps.masterdata.models import Vehicle
from apps.operations.models import Dispatch, Trip
from apps.maintenance.models import (
    AssetType,
    DepreciationEntry,
    Tyre,
    TyreFitment,
    VehicleAssetBook,
    VehicleAssetStatus,
)
from .utils import get_user_uuid


def record_vehicle_replacement(
    asset_book_id: uuid.UUID,
    replaced_by_vehicle_id: uuid.UUID,
    replacement_date: datetime.date,
    user=None,
) -> VehicleAssetBook:
    book = VehicleAssetBook.objects.select_related("vehicle").filter(id=asset_book_id).first()
    if not book:
        raise NotFoundError(f"Vehicle asset book {asset_book_id} not found.")

    if book.status != VehicleAssetStatus.ACTIVE:
        raise BusinessRuleViolation(
            f"Vehicle asset book {asset_book_id} is not active (status: {book.status})."
        )

    if replaced_by_vehicle_id == book.vehicle_id:
        raise BusinessRuleViolation("Vehicle cannot be replaced by itself.")

    rep_vehicle = Vehicle.objects.filter(id=replaced_by_vehicle_id, deleted_at__isnull=True).first()
    if not rep_vehicle:
        raise NotFoundError(f"Replacement vehicle {replaced_by_vehicle_id} not found or deleted.")

    if rep_vehicle.company_id != book.vehicle.company_id:
        raise BusinessRuleViolation("Replacement vehicle company does not match asset company.")

    user_id = get_user_uuid(user)
    book.status = VehicleAssetStatus.REPLACED
    book.replaced_by_vehicle = rep_vehicle
    book.replacement_date = replacement_date
    book.updated_by = user_id
    book.save(update_fields=["status", "replaced_by_vehicle", "replacement_date", "updated_by", "updated_at"])
    return book


def dispose_vehicle(
    asset_book_id: uuid.UUID,
    disposal_date: datetime.date,
    disposal_value: Decimal | None,
    disposal_reason: str,
    user=None,
) -> VehicleAssetBook:
    book = VehicleAssetBook.objects.select_related("vehicle").filter(id=asset_book_id).first()
    if not book:
        raise NotFoundError(f"Vehicle asset book {asset_book_id} not found.")

    if book.status != VehicleAssetStatus.ACTIVE:
        raise BusinessRuleViolation(
            f"Vehicle asset book {asset_book_id} is not active (status: {book.status})."
        )

    vehicle = book.vehicle
    open_trip_statuses = [
        "created",
        "dispatched",
        "started",
        "in_transit",
        "arrived",
        "delivered",
    ]
    if Trip.objects.filter(
        Q(vehicle_id=vehicle.id) | Q(trailer_id=vehicle.id),
        status__in=open_trip_statuses,
    ).exists():
        raise BusinessRuleViolation(
            f"Vehicle {vehicle.unit_no} has an open trip. Cannot dispose vehicle."
        )

    if Dispatch.objects.filter(
        Q(vehicle_id=vehicle.id) | Q(trailer_id=vehicle.id),
        is_active=True,
    ).exclude(status="cancelled").exists():
        raise BusinessRuleViolation(
            f"Vehicle {vehicle.unit_no} is on an active dispatch. Cannot dispose vehicle."
        )

    has_fitted_tyres = (
        Tyre.objects.filter(current_vehicle=vehicle, status="fitted").exists()
        or TyreFitment.objects.filter(vehicle=vehicle, removed_at__isnull=True).exists()
    )
    if has_fitted_tyres:
        raise BusinessRuleViolation(
            f"Vehicle {vehicle.unit_no} has tyres fitted. Remove all tyres before disposing vehicle."
        )

    with transaction.atomic():
        user_id = get_user_uuid(user)
        book.status = VehicleAssetStatus.DISPOSED
        book.disposal_date = disposal_date
        book.disposal_value = disposal_value if disposal_value is not None else Decimal("0.00")
        book.disposal_reason = disposal_reason
        book.updated_by = user_id
        book.save(
            update_fields=[
                "status",
                "disposal_date",
                "disposal_value",
                "disposal_reason",
                "updated_by",
                "updated_at",
            ]
        )

        vehicle.current_status = "disposed"
        vehicle.updated_by = user_id
        vehicle.save(update_fields=["current_status", "updated_by", "updated_at"])

    return book


def run_depreciation(
    company_id: uuid.UUID,
    financial_period_id: uuid.UUID,
    user=None,
) -> int:
    period = FinancialPeriod.objects.filter(id=financial_period_id, company_id=company_id).first()
    if not period:
        raise NotFoundError(f"Financial period {financial_period_id} not found for company {company_id}.")

    if period.status != "open":
        raise BusinessRuleViolation(
            f"Financial period {period.name} is not open (status: {period.status})."
        )

    books = (
        VehicleAssetBook.objects.filter(
            vehicle__company_id=company_id,
            status=VehicleAssetStatus.ACTIVE,
            acquisition_date__lte=period.end_date,
        )
        .select_related("vehicle")
    )

    created_count = 0
    user_id = get_user_uuid(user)

    with transaction.atomic():
        for book in books:
            # Skip if disposed or replaced before period start
            if book.disposal_date and book.disposal_date < period.start_date:
                continue
            if book.replacement_date and book.replacement_date < period.start_date:
                continue

            # Idempotency check: re-running the same period inserts nothing new
            if DepreciationEntry.objects.filter(
                vehicle_asset_book=book,
                financial_period=period,
            ).exists():
                continue

            # Prior accumulated depreciation
            prior_accumulated = (
                DepreciationEntry.objects.filter(vehicle_asset_book=book).aggregate(
                    total=Sum("amount")
                )["total"]
                or Decimal("0.00")
            )

            book_value = book.acquisition_cost - prior_accumulated
            remaining_depreciable = book_value - book.residual_value

            if remaining_depreciable <= Decimal("0.00"):
                continue

            monthly_amount = round(
                (book.acquisition_cost - book.residual_value) / Decimal(book.useful_life_months),
                2,
            )
            actual_amount = min(monthly_amount, remaining_depreciable)

            new_accumulated = prior_accumulated + actual_amount
            new_book_value = book.acquisition_cost - new_accumulated

            entry = DepreciationEntry.objects.create(
                asset_type=AssetType.VEHICLE,
                vehicle_asset_book=book,
                financial_period=period,
                amount=actual_amount,
                accumulated_amount=new_accumulated,
                book_value=new_book_value,
                created_by=user_id,
                updated_by=user_id,
            )
            created_count += 1

            from core.events import publish

            e_id = entry.id
            transaction.on_commit(lambda entry_id=e_id: publish("depreciation_entry_created", entry_id=entry_id))

    return created_count
