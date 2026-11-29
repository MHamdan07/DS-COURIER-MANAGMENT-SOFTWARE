from decimal import Decimal
from typing import Any
import uuid
from django.db import transaction
from django.utils import timezone
from core.exceptions import BusinessRuleViolation, PermissionDeniedError
from core.permissions import can
from apps.platform.services.approval_service import (
    handle_missing_approval_rule,
    has_applicable_rule,
    submit_for_approval,
)
from apps.masterdata.models import Driver
from apps.operations.models import Trip
from apps.costs.models import Incentive, IncentiveStatus
from apps.costs.services.closed_period_guard import check_closed_financial_period


def create_incentive(
    company_id: uuid.UUID,
    driver_id: uuid.UUID,
    amount: Decimal,
    incentive_type: str,
    trip_id: uuid.UUID | None = None,
    incentive_date=None,
    user: Any = None,
) -> Incentive:
    """
    Creates a new draft driver incentive.
    """
    if amount <= 0:
        raise BusinessRuleViolation("Incentive amount must be greater than zero.")

    driver = Driver.objects.filter(id=driver_id, company_id=company_id).first()
    if not driver:
        raise BusinessRuleViolation(f"Driver {driver_id} does not belong to company {company_id}.")

    if user and driver.home_branch_id and not can(user, "incentives:write", branch_id=driver.home_branch_id):
        raise PermissionDeniedError(f"Permission incentives:write required in branch {driver.home_branch_id}.")

    if trip_id:
        trip = Trip.objects.filter(id=trip_id, company_id=company_id).first()
        if not trip:
            raise BusinessRuleViolation(f"Trip {trip_id} does not belong to company {company_id}.")
        if trip.driver_id and str(trip.driver_id) != str(driver_id):
            raise BusinessRuleViolation(
                f"Incentive driver {driver_id} does not match trip driver {trip.driver_id}."
            )

    if incentive_date is None:
        incentive_date = timezone.now().date()

    user_id = getattr(user, "id", user)

    incentive = Incentive.objects.create(
        company_id=company_id,
        driver_id=driver_id,
        trip_id=trip_id,
        incentive_date=incentive_date,
        incentive_type=incentive_type,
        amount=amount,
        status=IncentiveStatus.DRAFT,
        created_by=user_id,
        updated_by=user_id,
    )
    return incentive


def submit_incentive(incentive_id: uuid.UUID, user: Any = None) -> Incentive:
    """
    Submits an incentive for approval.
    - Closed period check on incentive_date
    - Requires incentives:write
    - Submits for approval or auto-approves if no rule matches
    """
    incentive = Incentive.objects.select_related("driver").filter(id=incentive_id).first()
    if not incentive:
        raise BusinessRuleViolation(f"Incentive {incentive_id} not found.")

    branch_id = incentive.driver.home_branch_id if incentive.driver else None
    if user and branch_id and not can(user, "incentives:write", branch_id=branch_id):
        raise PermissionDeniedError(f"Permission incentives:write required in branch {branch_id}.")

    if incentive.status != IncentiveStatus.DRAFT:
        raise BusinessRuleViolation(
            f"Incentive {incentive_id} is not in draft status (found: {incentive.status})."
        )

    check_closed_financial_period(incentive.company_id, incentive.incentive_date)

    with transaction.atomic():
        incentive.status = IncentiveStatus.SUBMITTED
        incentive.updated_by = getattr(user, "id", user)
        incentive.save(update_fields=["status", "updated_by", "updated_at"])

        if has_applicable_rule(incentive.company_id, "incentive", incentive.amount):
            submit_for_approval(
                company_id=incentive.company_id,
                branch_id=branch_id,
                document_type="incentive",
                document_id=incentive.id,
                amount=incentive.amount,
                requested_by=user,
            )
        else:
            handle_missing_approval_rule(
                company_id=incentive.company_id,
                branch_id=branch_id,
                document_type="incentive",
                document_id=incentive.id,
                amount=incentive.amount,
                requested_by=user,
            )
            incentive.status = IncentiveStatus.APPROVED
            incentive.save(update_fields=["status", "updated_at"])

            from core.events import publish

            i_id = incentive.id
            transaction.on_commit(lambda: publish("incentive_approved", incentive_id=i_id))

    return incentive
