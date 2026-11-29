from decimal import Decimal
from typing import Any
import uuid
from django.db import transaction
from django.db.models import Sum
from django.utils import timezone
from core.exceptions import BusinessRuleViolation, PermissionDeniedError
from core.permissions import can
from apps.platform.services.number_sequence_service import get_next_number
from apps.masterdata.models import Driver
from apps.operations.models import Trip, TripStatus
from apps.costs.models import AdvanceStatus, DriverAdvance, Expense, ExpenseStatus
from apps.costs.services.closed_period_guard import check_closed_financial_period


def issue_driver_advance(
    company_id: uuid.UUID,
    driver_id: uuid.UUID,
    amount: Decimal,
    trip_id: uuid.UUID | None = None,
    advance_no: str | None = None,
    user: Any = None,
) -> DriverAdvance:
    """
    Issues a driver advance.
    - Requires 'advances:write' on driver's home branch
    - Refuses if financial period for today is closed
    - If trip is linked: trip must be open and assigned to this driver
    - Auto-generates advance_no (<BRANCH_CODE>-ADV)
    """
    if amount <= 0:
        raise BusinessRuleViolation("Advance amount must be greater than zero.")

    driver = Driver.objects.filter(id=driver_id, company_id=company_id, deleted_at__isnull=True).first()
    if not driver:
        raise BusinessRuleViolation(f"Driver {driver_id} not found or deleted.")

    if not driver.home_branch_id:
        raise BusinessRuleViolation(f"Driver {driver_id} has no home branch assigned for advance numbering.")

    if user and not can(user, "advances:write", branch_id=driver.home_branch_id):
        raise PermissionDeniedError(f"Permission advances:write required in branch {driver.home_branch_id}.")

    # Closed period check on current date
    today = timezone.now().date()
    check_closed_financial_period(company_id, today)

    if trip_id:
        trip = Trip.objects.filter(id=trip_id, company_id=company_id).first()
        if not trip:
            raise BusinessRuleViolation(f"Trip {trip_id} not found.")

        if trip.driver_id and str(trip.driver_id) != str(driver_id):
            raise BusinessRuleViolation(
                f"Trip {trip_id} driver {trip.driver_id} does not match advance driver {driver_id}."
            )

        open_statuses = [
            TripStatus.CREATED,
            TripStatus.DISPATCHED,
            TripStatus.STARTED,
            TripStatus.IN_TRANSIT,
            TripStatus.ARRIVED,
            TripStatus.DELIVERED,
        ]
        if trip.status not in open_statuses:
            raise BusinessRuleViolation(f"Trip {trip.trip_no} is not open (status: {trip.status}).")

    if not advance_no:
        advance_no = get_next_number(company_id, driver.home_branch_id, "advance", date=today)

    user_id = getattr(user, "id", user)

    advance = DriverAdvance.objects.create(
        company_id=company_id,
        advance_no=advance_no,
        driver_id=driver_id,
        trip_id=trip_id,
        amount=amount,
        issued_at=timezone.now(),
        issued_by_id=user_id,
        settled_amount=Decimal("0.00"),
        status=AdvanceStatus.OPEN,
        created_by=user_id,
        updated_by=user_id,
    )

    from core.events import publish

    adv_id = advance.id
    transaction.on_commit(lambda: publish("advance_issued", advance_id=adv_id))

    return advance


def refresh_advance_settlement(advance_id: uuid.UUID) -> Decimal:
    """
    Recalculates settled_amount for the advance based on linked approved/reconciled expenses.
    """
    advance = DriverAdvance.objects.filter(id=advance_id).first()
    if not advance:
        return Decimal("0.00")

    agg = Expense.objects.filter(
        driver_advance_id=advance_id,
        status__in=[ExpenseStatus.APPROVED, ExpenseStatus.RECONCILED],
    ).aggregate(total=Sum("amount"))

    settled = agg["total"] or Decimal("0.00")
    advance.settled_amount = settled
    advance.save(update_fields=["settled_amount", "updated_at"])
    return settled


def settle_driver_advance(advance_id: uuid.UUID, user: Any = None) -> Decimal:
    """
    Settles an open driver advance.
    - Requires 'expenses:reconcile'
    - Checks closed period
    - Refreshes settlement
    - Marks status as 'settled'
    - Returns remaining balance (amount - settled_amount)
    """
    advance = DriverAdvance.objects.filter(id=advance_id).first()
    if not advance:
        raise BusinessRuleViolation(f"Driver advance {advance_id} not found.")

    if user and not can(user, "expenses:reconcile"):
        raise PermissionDeniedError("Permission expenses:reconcile required.")

    if advance.status != AdvanceStatus.OPEN:
        raise BusinessRuleViolation(f"Driver advance {advance.advance_no} is already settled.")

    today = timezone.now().date()
    check_closed_financial_period(advance.company_id, today)

    with transaction.atomic():
        settled = refresh_advance_settlement(advance_id)
        advance.refresh_from_db()
        balance = advance.amount - advance.settled_amount

        user_id = getattr(user, "id", user)
        advance.status = AdvanceStatus.SETTLED
        advance.updated_by = user_id
        advance.save(update_fields=["status", "updated_by", "updated_at"])

    return balance


def get_advance_balance(advance_id: uuid.UUID) -> Decimal | None:
    """
    Returns the balance of an advance (amount - settled_amount).
    """
    advance = DriverAdvance.objects.filter(id=advance_id).first()
    if not advance:
        return None
    return advance.amount - advance.settled_amount
