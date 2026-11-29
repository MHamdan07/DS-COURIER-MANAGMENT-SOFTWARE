from datetime import datetime, timedelta, time
from decimal import Decimal
from typing import Any
import uuid
from django.db import transaction
from django.db.models import Count, F, Q, Sum
from django.db.models.functions import Coalesce
from django.utils import timezone
from core.exceptions import BusinessRuleViolation, PermissionDeniedError
from core.permissions import can
from apps.platform.models import FinancialPeriod
from apps.masterdata.models import Vehicle
from apps.operations.models import Trip
from apps.costs.models import (
    AllocationBasis,
    AllocationSourceType,
    CostAllocation,
    Expense,
    ExpenseStatus,
)


def allocate_costs(
    company_id: uuid.UUID,
    financial_period_id: uuid.UUID,
    source_type: str,
    basis: str,
    amount: Decimal | None = None,
    source_id: uuid.UUID | None = None,
    cost_centre_id: uuid.UUID | None = None,
    user: Any = None,
) -> int:
    """
    Allocates costs (an expense or overhead) across company vehicles for a financial period.
    - Period must be open.
    - Source 'expense' must be approved or reconciled.
    - Basis: 'km' (distance sum), 'trips' (trip count), or 'fixed' (equal 1 per vehicle).
    - Rounding remainder is assigned to the vehicle with the largest share (tie: lowest vehicle_id).
    - Duplicate allocation is refused.
    - Returns count of vehicle allocations created.
    """
    if user and not (can(user, "costs:allocate") or can(user, "cost_allocation:execute")):
        raise PermissionDeniedError("Permission costs:allocate required.")

    if basis not in AllocationBasis.values:
        raise BusinessRuleViolation(f"Invalid basis: {basis}. Allowed: {list(AllocationBasis.values)}")

    if source_type not in AllocationSourceType.values:
        raise BusinessRuleViolation(f"Invalid source_type: {source_type}. Allowed: {list(AllocationSourceType.values)}")

    period = FinancialPeriod.objects.filter(id=financial_period_id, company_id=company_id).first()
    if not period:
        raise BusinessRuleViolation(f"Financial period {financial_period_id} not found for company {company_id}.")

    if period.status != "open":
        raise BusinessRuleViolation(f"Financial period {period.period_no} is not open (status: {period.status}).")

    if source_type == AllocationSourceType.EXPENSE:
        if not source_id:
            raise BusinessRuleViolation("source_id is required when source_type is expense.")

        expense = Expense.objects.filter(id=source_id, company_id=company_id).first()
        if not expense:
            raise BusinessRuleViolation(f"Expense {source_id} not found.")

        if expense.status not in [ExpenseStatus.APPROVED, ExpenseStatus.RECONCILED]:
            raise BusinessRuleViolation(
                f"Expense {expense.expense_no} must be approved or reconciled to allocate (status: {expense.status})."
            )

        target_amount = amount if amount is not None else expense.amount
    else:  # OVERHEAD
        if source_id is not None:
            raise BusinessRuleViolation("source_id must be NULL when source_type is overhead.")

        if amount is None or amount <= 0:
            raise BusinessRuleViolation("Positive allocation amount required for overhead.")

        target_amount = amount

    # Prevent re-running allocation for the same source / overhead in this period
    existing = CostAllocation.objects.filter(
        company_id=company_id,
        financial_period_id=financial_period_id,
        source_type=source_type,
        source_id=source_id,
        cost_centre_id=cost_centre_id,
    )
    if existing.exists():
        raise BusinessRuleViolation(
            "Cost allocation already exists for this source and financial period (re-running refused)."
        )

    # Calculate period date range (inclusive start to end of period end date)
    period_start_dt = timezone.make_aware(datetime.combine(period.start_date, time.min))
    period_end_dt = timezone.make_aware(datetime.combine(period.end_date + timedelta(days=1), time.min))

    # Fetch active vehicles for company
    vehicles = list(
        Vehicle.objects.filter(company_id=company_id, deleted_at__isnull=True).order_by("id")
    )
    if not vehicles:
        raise BusinessRuleViolation("No active vehicles found for company to allocate costs.")

    weights = {}

    if basis == AllocationBasis.KM:
        for v in vehicles:
            trip_km = (
                Trip.objects.filter(
                    vehicle_id=v.id,
                    end_at__isnull=False,
                    end_at__gte=period_start_dt,
                    end_at__lt=period_end_dt,
                )
                .annotate(
                    eff_dist=Coalesce(F("distance_km"), F("tracker_distance_km"), Decimal("0.0"))
                )
                .aggregate(total=Sum("eff_dist"))["total"]
                or Decimal("0.0")
            )
            weights[v.id] = Decimal(str(trip_km))

    elif basis == AllocationBasis.TRIPS:
        for v in vehicles:
            trip_cnt = Trip.objects.filter(
                vehicle_id=v.id,
                end_at__isnull=False,
                end_at__gte=period_start_dt,
                end_at__lt=period_end_dt,
            ).count()
            weights[v.id] = Decimal(str(trip_cnt))

    elif basis == AllocationBasis.FIXED:
        for v in vehicles:
            weights[v.id] = Decimal("1.0")

    total_weight = sum(weights.values())
    if total_weight <= 0:
        raise BusinessRuleViolation(
            f"Total allocation weight across vehicles is zero. Cannot allocate costs on {basis} basis."
        )

    # Calculate raw shares rounded to 2 decimals
    shares = {}
    for vid, weight in weights.items():
        if weight > 0:
            share = round((weight / total_weight) * target_amount, 2)
            shares[vid] = share

    allocated_sum = sum(shares.values())
    remainder = target_amount - allocated_sum

    # Distribute rounding remainder to vehicle with largest share (tie-breaker: lowest vehicle_id str)
    if remainder != Decimal("0.00") and shares:
        sorted_shares = sorted(
            shares.items(),
            key=lambda item: (-item[1], str(item[0])),
        )
        top_vid = sorted_shares[0][0]
        shares[top_vid] = shares[top_vid] + remainder

    user_id = getattr(user, "id", user)
    allocations_to_create = []

    for vid, share_amt in shares.items():
        if share_amt > Decimal("0.00"):
            allocations_to_create.append(
                CostAllocation(
                    company_id=company_id,
                    financial_period_id=financial_period_id,
                    source_type=source_type,
                    source_id=source_id,
                    cost_centre_id=cost_centre_id,
                    vehicle_id=vid,
                    amount=share_amt,
                    basis=basis,
                    created_by=user_id,
                    updated_by=user_id,
                )
            )

    with transaction.atomic():
        CostAllocation.objects.bulk_create(allocations_to_create)

    return len(allocations_to_create)
