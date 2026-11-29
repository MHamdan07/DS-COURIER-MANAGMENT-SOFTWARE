from core.exceptions import BusinessRuleViolation
from apps.costs.models import (
    AdvanceStatus,
    DriverAdvance,
    Expense,
    ExpenseStatus,
    FuelStatus,
    FuelTransaction,
    Incentive,
    IncentiveStatus,
)


def check_trip_costs_before_close(trip, user=None) -> None:
    """
    Guard function executed when transitioning a trip to 'financially_closed'.
    Refuses if any fuel, expense, or incentive is in draft/submitted,
    or if an advance is open for this trip.
    """
    trip_id = getattr(trip, "id", trip)
    trip_no = getattr(trip, "trip_no", str(trip_id))

    if FuelTransaction.objects.filter(trip_id=trip_id, status__in=[FuelStatus.DRAFT, FuelStatus.SUBMITTED]).exists():
        raise BusinessRuleViolation(
            f"Cannot financially close trip {trip_no}: outstanding draft or submitted fuel transactions exist."
        )

    if Expense.objects.filter(trip_id=trip_id, status__in=[ExpenseStatus.DRAFT, ExpenseStatus.SUBMITTED]).exists():
        raise BusinessRuleViolation(
            f"Cannot financially close trip {trip_no}: outstanding draft or submitted expenses exist."
        )

    if Incentive.objects.filter(trip_id=trip_id, status__in=[IncentiveStatus.DRAFT, IncentiveStatus.SUBMITTED]).exists():
        raise BusinessRuleViolation(
            f"Cannot financially close trip {trip_no}: outstanding draft or submitted incentives exist."
        )

    if DriverAdvance.objects.filter(trip_id=trip_id, status=AdvanceStatus.OPEN).exists():
        raise BusinessRuleViolation(
            f"Cannot financially close trip {trip_no}: open driver advances exist."
        )
