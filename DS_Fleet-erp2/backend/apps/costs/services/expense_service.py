from decimal import Decimal
from typing import Any
import uuid
from django.db import transaction
from django.db.models import Sum
from django.utils import timezone
from core.exceptions import BusinessRuleViolation, PermissionDeniedError
from core.permissions import can
from apps.platform.services.approval_service import (
    handle_missing_approval_rule,
    has_applicable_rule,
    submit_for_approval,
)
from apps.platform.services.notification_service import notify_role
from apps.platform.services.number_sequence_service import get_next_number
from apps.operations.services.exception_service import raise_exception
from apps.masterdata.models import Driver, Vehicle, Vendor
from apps.operations.models import Job, Trip, TripStatus
from apps.costs.models import (
    DriverAdvance,
    Expense,
    ExpenseCategory,
    ExpensePolicy,
    ExpenseStatus,
    PolicyAppliesTo,
    PolicyLimitBasis,
)
from apps.costs.services.closed_period_guard import check_closed_financial_period
from apps.costs.services.advance_service import refresh_advance_settlement


def enrich_and_validate_expense_data(
    company_id: uuid.UUID,
    branch_id: uuid.UUID,
    category_id: uuid.UUID,
    trip_id: uuid.UUID | None = None,
    job_id: uuid.UUID | None = None,
    driver_id: uuid.UUID | None = None,
    vehicle_id: uuid.UUID | None = None,
    vendor_id: uuid.UUID | None = None,
    cost_centre_id: uuid.UUID | None = None,
    driver_advance_id: uuid.UUID | None = None,
    receipt_document_id: uuid.UUID | None = None,
) -> dict:
    """
    Validates same-company consistency, fills trip/advance relations,
    and rejects conflicting job, vehicle, or driver references.
    """
    category = ExpenseCategory.objects.filter(id=category_id, company_id=company_id).first()
    if not category:
        raise BusinessRuleViolation(f"Expense category {category_id} does not belong to company {company_id}.")

    filled_job_id = job_id
    filled_vehicle_id = vehicle_id
    filled_driver_id = driver_id

    if trip_id:
        trip = Trip.objects.filter(id=trip_id, company_id=company_id).first()
        if not trip:
            raise BusinessRuleViolation(f"Trip {trip_id} does not belong to company {company_id}.")

        if filled_job_id is None:
            filled_job_id = trip.job_id
        elif str(filled_job_id) != str(trip.job_id):
            raise BusinessRuleViolation(f"Expense job_id {filled_job_id} does not match trip job_id {trip.job_id}.")

        if filled_vehicle_id is None:
            filled_vehicle_id = trip.vehicle_id
        elif str(filled_vehicle_id) != str(trip.vehicle_id):
            raise BusinessRuleViolation(f"Expense vehicle_id {filled_vehicle_id} does not match trip vehicle_id {trip.vehicle_id}.")

        if filled_driver_id is None:
            filled_driver_id = trip.driver_id
        elif trip.driver_id and str(filled_driver_id) != str(trip.driver_id):
            raise BusinessRuleViolation(f"Expense driver_id {filled_driver_id} does not match trip driver_id {trip.driver_id}.")

    if driver_advance_id:
        adv = DriverAdvance.objects.filter(id=driver_advance_id, company_id=company_id).first()
        if not adv:
            raise BusinessRuleViolation(f"Driver advance {driver_advance_id} does not belong to company {company_id}.")

        if filled_driver_id is None:
            filled_driver_id = adv.driver_id
        elif str(filled_driver_id) != str(adv.driver_id):
            raise BusinessRuleViolation(f"Expense driver_id {filled_driver_id} does not match advance driver_id {adv.driver_id}.")

    if filled_driver_id:
        if not Driver.objects.filter(id=filled_driver_id, company_id=company_id).exists():
            raise BusinessRuleViolation(f"Driver {filled_driver_id} does not belong to company {company_id}.")

    if filled_vehicle_id:
        if not Vehicle.objects.filter(id=filled_vehicle_id, company_id=company_id).exists():
            raise BusinessRuleViolation(f"Vehicle {filled_vehicle_id} does not belong to company {company_id}.")

    if filled_job_id:
        if not Job.objects.filter(id=filled_job_id, company_id=company_id).exists():
            raise BusinessRuleViolation(f"Job {filled_job_id} does not belong to company {company_id}.")

    if vendor_id:
        if not Vendor.objects.filter(id=vendor_id, company_id=company_id).exists():
            raise BusinessRuleViolation(f"Vendor {vendor_id} does not belong to company {company_id}.")

    return {
        "job_id": filled_job_id,
        "vehicle_id": filled_vehicle_id,
        "driver_id": filled_driver_id,
    }


def create_expense(
    company_id: uuid.UUID,
    branch_id: uuid.UUID,
    expense_date,
    expense_category_id: uuid.UUID,
    amount: Decimal,
    trip_id: uuid.UUID | None = None,
    job_id: uuid.UUID | None = None,
    driver_id: uuid.UUID | None = None,
    vehicle_id: uuid.UUID | None = None,
    vendor_id: uuid.UUID | None = None,
    cost_centre_id: uuid.UUID | None = None,
    driver_advance_id: uuid.UUID | None = None,
    description: str | None = None,
    receipt_no: str | None = None,
    receipt_document_id: uuid.UUID | None = None,
    expense_no: str | None = None,
    user: Any = None,
) -> Expense:
    """
    Creates a new draft expense with sequence numbering and relation autofill/validation.
    """
    if user and not can(user, "expenses:write", branch_id=branch_id):
        raise PermissionDeniedError(f"Permission expenses:write required in branch {branch_id}.")

    if amount <= 0:
        raise BusinessRuleViolation("Expense amount must be greater than zero.")

    # Block saving expense if date falls in a closed financial period (#46)
    check_closed_financial_period(company_id, expense_date)

    enriched = enrich_and_validate_expense_data(
        company_id=company_id,
        branch_id=branch_id,
        category_id=expense_category_id,
        trip_id=trip_id,
        job_id=job_id,
        driver_id=driver_id,
        vehicle_id=vehicle_id,
        vendor_id=vendor_id,
        cost_centre_id=cost_centre_id,
        driver_advance_id=driver_advance_id,
        receipt_document_id=receipt_document_id,
    )

    t_date = expense_date.date() if hasattr(expense_date, "date") else expense_date
    if not expense_no:
        expense_no = get_next_number(company_id, branch_id, "expense", date=t_date)

    user_id = getattr(user, "id", user)

    expense = Expense.objects.create(
        company_id=company_id,
        branch_id=branch_id,
        expense_no=expense_no,
        expense_date=expense_date,
        expense_category_id=expense_category_id,
        amount=amount,
        trip_id=trip_id,
        job_id=enriched["job_id"],
        driver_id=enriched["driver_id"],
        vehicle_id=enriched["vehicle_id"],
        vendor_id=vendor_id,
        cost_centre_id=cost_centre_id,
        driver_advance_id=driver_advance_id,
        description=description,
        receipt_no=receipt_no,
        receipt_document_id=receipt_document_id,
        status=ExpenseStatus.DRAFT,
        created_by=user_id,
        updated_by=user_id,
    )
    return expense


def update_expense(
    expense_id: uuid.UUID,
    data: dict,
    user: Any = None,
) -> Expense:
    """
    Updates an expense. Drafts may be edited only while 'draft'.
    """
    expense = Expense.objects.filter(id=expense_id).first()
    if not expense:
        raise BusinessRuleViolation(f"Expense {expense_id} not found.")

    if expense.status != ExpenseStatus.DRAFT:
        raise BusinessRuleViolation(
            f"Expense {expense.expense_no} cannot be edited (status: {expense.status}; required: draft)."
        )

    branch_id = data.get("branch_id", expense.branch_id)
    user_id = getattr(user, "id", None) or getattr(user, "pk", None)
    is_creator = str(expense.created_by) == str(user_id) if user_id and expense.created_by else False
    has_perm = can(user, "expenses:write", branch_id=branch_id) if user else False
    if user and not (is_creator or has_perm or getattr(user, "is_superuser", False)):
        raise PermissionDeniedError(f"Permission expenses:write required in branch {branch_id}.")

    new_date = data.get("expense_date", expense.expense_date)
    check_closed_financial_period(expense.company_id, new_date)

    enriched = enrich_and_validate_expense_data(
        company_id=expense.company_id,
        branch_id=branch_id,
        category_id=data.get("expense_category_id", expense.expense_category_id),
        trip_id=data.get("trip_id", expense.trip_id),
        job_id=data.get("job_id", expense.job_id),
        driver_id=data.get("driver_id", expense.driver_id),
        vehicle_id=data.get("vehicle_id", expense.vehicle_id),
        vendor_id=data.get("vendor_id", expense.vendor_id),
        cost_centre_id=data.get("cost_centre_id", expense.cost_centre_id),
        driver_advance_id=data.get("driver_advance_id", expense.driver_advance_id),
        receipt_document_id=data.get("receipt_document_id", expense.receipt_document_id),
    )

    old_values = {
        "expense_no": expense.expense_no,
        "amount": str(expense.amount),
        "expense_date": str(expense.expense_date),
        "status": expense.status,
    }

    for field, value in data.items():
        if hasattr(expense, field) and field not in ["id", "expense_no", "company_id", "status"]:
            setattr(expense, field, value)

    expense.job_id = enriched["job_id"]
    expense.vehicle_id = enriched["vehicle_id"]
    expense.driver_id = enriched["driver_id"]

    expense.updated_by = user_id
    expense.save()

    from apps.platform.models import AuditLog
    user_obj = user if hasattr(user, "is_authenticated") and user.is_authenticated else None
    AuditLog.objects.create(
        company_id=expense.company_id,
        branch_id=expense.branch_id,
        user=user_obj,
        action="update",
        entity_type="expense",
        entity_id=expense.id,
        old_values=old_values,
        new_values={
            "expense_no": expense.expense_no,
            "amount": str(expense.amount),
            "expense_date": str(expense.expense_date),
            "status": expense.status,
        },
    )
    return expense


def delete_expense(
    expense_id: uuid.UUID,
    user: Any = None,
) -> None:
    """
    Deletes a draft expense (#59).
    Drafts may be deleted by their creator or anyone holding 'expenses:write'.
    Logs deletion in the Audit Trail.
    """
    expense = Expense.objects.filter(id=expense_id).first()
    if not expense:
        raise BusinessRuleViolation(f"Expense {expense_id} not found.")

    if expense.status != ExpenseStatus.DRAFT:
        raise BusinessRuleViolation(
            f"Expense {expense.expense_no} cannot be deleted (status: {expense.status}; required: draft)."
        )

    user_id = getattr(user, "id", None) or getattr(user, "pk", None)
    is_creator = str(expense.created_by) == str(user_id) if user_id and expense.created_by else False
    has_perm = can(user, "expenses:write", branch_id=expense.branch_id) if user else False
    if user and not (is_creator or has_perm or getattr(user, "is_superuser", False)):
        raise PermissionDeniedError(
            f"Permission expenses:write required to delete draft expense {expense.expense_no}."
        )

    from apps.platform.models import AuditLog
    user_obj = user if hasattr(user, "is_authenticated") and user.is_authenticated else None
    AuditLog.objects.create(
        company_id=expense.company_id,
        branch_id=expense.branch_id,
        user=user_obj,
        action="delete",
        entity_type="expense",
        entity_id=expense.id,
        old_values={
            "expense_no": expense.expense_no,
            "amount": str(expense.amount),
            "expense_date": str(expense.expense_date),
            "status": expense.status,
            "category_id": str(expense.expense_category_id),
            "trip_id": str(expense.trip_id) if expense.trip_id else None,
        },
        new_values={},
    )
    expense.delete()


def check_expense_controls(expense: Expense) -> None:
    """
    Performs 7 control checks on the expense.
    Controls only FLAG (raise_exception), NEVER block submission.
    1. expense_above_limit (per_transaction, per_day, per_trip)
    2. expense_missing_receipt
    3. expense_duplicate_receipt
    4. expense_unusual_amount
    5. expense_unapproved_category
    6. expense_closed_trip
    7. expense_unavailable_vehicle
    """
    category = expense.expense_category

    # 1 & 4. Policies check
    policies = ExpensePolicy.objects.filter(
        expense_category=category,
        status="active",
    )
    for pol in policies:
        applies = (
            (pol.applies_to == PolicyAppliesTo.TRIP and expense.trip_id is not None)
            or (pol.applies_to == PolicyAppliesTo.DRIVER and expense.driver_id is not None)
            or (pol.applies_to == PolicyAppliesTo.VEHICLE and expense.vehicle_id is not None)
        )
        if not applies:
            continue

        # 1. Limit amount checks
        if pol.limit_amount is not None:
            if pol.limit_basis == PolicyLimitBasis.PER_TRANSACTION:
                if expense.amount > pol.limit_amount:
                    raise_exception(
                        company_id=expense.company_id,
                        branch_id=expense.branch_id,
                        exception_type="expense_above_limit",
                        source_module="expense",
                        vehicle_id=expense.vehicle_id,
                        driver_id=expense.driver_id,
                        job_id=expense.job_id,
                        trip_id=expense.trip_id,
                        source_entity_type="expense",
                        source_entity_id=expense.id,
                    )
                    notify_role(
                        alert_type_code="expense_over_limit",
                        company_id=expense.company_id,
                        branch_id=expense.branch_id,
                        title="Expense Over Transaction Limit",
                        message=f"Expense {expense.expense_no} of {expense.amount} exceeds limit of {pol.limit_amount}",
                        entity_type="expenses",
                        entity_id=expense.id,
                    )

            elif pol.limit_basis == PolicyLimitBasis.PER_DAY:
                if pol.applies_to == PolicyAppliesTo.DRIVER and expense.driver_id is not None:
                    driver_day_total = (
                        Expense.objects.filter(
                            expense_category=category,
                            driver_id=expense.driver_id,
                            expense_date=expense.expense_date,
                            status__in=[ExpenseStatus.SUBMITTED, ExpenseStatus.APPROVED, ExpenseStatus.RECONCILED],
                        ).aggregate(total=Sum("amount"))["total"]
                        or Decimal("0.00")
                    )
                    if driver_day_total > pol.limit_amount:
                        raise_exception(
                            company_id=expense.company_id,
                            branch_id=expense.branch_id,
                            exception_type="expense_above_limit",
                            source_module="expense",
                            vehicle_id=expense.vehicle_id,
                            driver_id=expense.driver_id,
                            job_id=expense.job_id,
                            trip_id=expense.trip_id,
                            source_entity_type="expense",
                            source_entity_id=expense.id,
                        )
                        notify_role(
                            alert_type_code="expense_over_limit",
                            company_id=expense.company_id,
                            branch_id=expense.branch_id,
                            title="Driver Daily Expense Limit Exceeded",
                            message=f"Driver daily expenses of {driver_day_total} exceed limit of {pol.limit_amount}",
                            entity_type="expenses",
                            entity_id=expense.id,
                        )

                elif pol.applies_to == PolicyAppliesTo.VEHICLE and expense.vehicle_id is not None:
                    veh_day_total = (
                        Expense.objects.filter(
                            expense_category=category,
                            vehicle_id=expense.vehicle_id,
                            expense_date=expense.expense_date,
                            status__in=[ExpenseStatus.SUBMITTED, ExpenseStatus.APPROVED, ExpenseStatus.RECONCILED],
                        ).aggregate(total=Sum("amount"))["total"]
                        or Decimal("0.00")
                    )
                    if veh_day_total > pol.limit_amount:
                        raise_exception(
                            company_id=expense.company_id,
                            branch_id=expense.branch_id,
                            exception_type="expense_above_limit",
                            source_module="expense",
                            vehicle_id=expense.vehicle_id,
                            driver_id=expense.driver_id,
                            job_id=expense.job_id,
                            trip_id=expense.trip_id,
                            source_entity_type="expense",
                            source_entity_id=expense.id,
                        )
                        notify_role(
                            alert_type_code="expense_over_limit",
                            company_id=expense.company_id,
                            branch_id=expense.branch_id,
                            title="Vehicle Daily Expense Limit Exceeded",
                            message=f"Vehicle daily expenses of {veh_day_total} exceed limit of {pol.limit_amount}",
                            entity_type="expenses",
                            entity_id=expense.id,
                        )

            elif pol.limit_basis == PolicyLimitBasis.PER_TRIP and expense.trip_id is not None:
                trip_total = (
                    Expense.objects.filter(
                        expense_category=category,
                        trip_id=expense.trip_id,
                        status__in=[ExpenseStatus.SUBMITTED, ExpenseStatus.APPROVED, ExpenseStatus.RECONCILED],
                    ).aggregate(total=Sum("amount"))["total"]
                    or Decimal("0.00")
                )
                if trip_total > pol.limit_amount:
                    raise_exception(
                        company_id=expense.company_id,
                        branch_id=expense.branch_id,
                        exception_type="expense_above_limit",
                        source_module="expense",
                        vehicle_id=expense.vehicle_id,
                        driver_id=expense.driver_id,
                        job_id=expense.job_id,
                        trip_id=expense.trip_id,
                        source_entity_type="expense",
                        source_entity_id=expense.id,
                    )
                    notify_role(
                        alert_type_code="expense_over_limit",
                        company_id=expense.company_id,
                        branch_id=expense.branch_id,
                        title="Trip Expense Limit Exceeded",
                        message=f"Trip expenses of {trip_total} exceed limit of {pol.limit_amount}",
                        entity_type="expenses",
                        entity_id=expense.id,
                    )

        # 4. Unusual amount threshold
        if pol.unusual_amount_threshold is not None and expense.amount > pol.unusual_amount_threshold:
            raise_exception(
                company_id=expense.company_id,
                branch_id=expense.branch_id,
                exception_type="expense_unusual_amount",
                source_module="expense",
                vehicle_id=expense.vehicle_id,
                driver_id=expense.driver_id,
                job_id=expense.job_id,
                trip_id=expense.trip_id,
                source_entity_type="expense",
                source_entity_id=expense.id,
            )

    # 2. expense_missing_receipt
    if category.requires_receipt and not expense.receipt_document_id:
        raise_exception(
            company_id=expense.company_id,
            branch_id=expense.branch_id,
            exception_type="expense_missing_receipt",
            source_module="expense",
            vehicle_id=expense.vehicle_id,
            driver_id=expense.driver_id,
            job_id=expense.job_id,
            trip_id=expense.trip_id,
            source_entity_type="expense",
            source_entity_id=expense.id,
        )

    # 3. expense_duplicate_receipt
    if expense.receipt_no and expense.receipt_no.strip():
        has_dup = (
            Expense.objects.filter(
                company_id=expense.company_id,
                receipt_no=expense.receipt_no.strip(),
            )
            .exclude(id=expense.id)
            .exclude(status=ExpenseStatus.REJECTED)
            .exists()
        )
        if has_dup:
            raise_exception(
                company_id=expense.company_id,
                branch_id=expense.branch_id,
                exception_type="expense_duplicate_receipt",
                source_module="expense",
                vehicle_id=expense.vehicle_id,
                driver_id=expense.driver_id,
                job_id=expense.job_id,
                trip_id=expense.trip_id,
                source_entity_type="expense",
                source_entity_id=expense.id,
            )

    # 5. expense_unapproved_category
    if not category.is_approved_category or category.status == "inactive":
        raise_exception(
            company_id=expense.company_id,
            branch_id=expense.branch_id,
            exception_type="expense_unapproved_category",
            source_module="expense",
            vehicle_id=expense.vehicle_id,
            driver_id=expense.driver_id,
            job_id=expense.job_id,
            trip_id=expense.trip_id,
            source_entity_type="expense",
            source_entity_id=expense.id,
        )

    # 6. expense_closed_trip
    if expense.trip_id is not None:
        trip = Trip.objects.filter(id=expense.trip_id).first()
        if trip and trip.status in [TripStatus.VERIFIED, TripStatus.FINANCIALLY_CLOSED]:
            raise_exception(
                company_id=expense.company_id,
                branch_id=expense.branch_id,
                exception_type="expense_closed_trip",
                source_module="expense",
                vehicle_id=expense.vehicle_id,
                driver_id=expense.driver_id,
                job_id=expense.job_id,
                trip_id=expense.trip_id,
                source_entity_type="expense",
                source_entity_id=expense.id,
            )

    # 7. expense_unavailable_vehicle
    if expense.vehicle_id is not None:
        veh = Vehicle.objects.filter(id=expense.vehicle_id).first()
        if veh and veh.current_status in [
            "in_workshop",
            "out_of_service",
            "disposed",
        ]:
            raise_exception(
                company_id=expense.company_id,
                branch_id=expense.branch_id,
                exception_type="expense_unavailable_vehicle",
                source_module="expense",
                vehicle_id=expense.vehicle_id,
                driver_id=expense.driver_id,
                job_id=expense.job_id,
                trip_id=expense.trip_id,
                source_entity_type="expense",
                source_entity_id=expense.id,
            )


def submit_expense(expense_id: uuid.UUID, user: Any = None) -> Expense:
    """
    Submits an expense for approval.
    Enforces closed period check, marks status 'submitted', runs 7 control checks (flags without blocking),
    and submits for approval or auto-approves if no approval rule applies.
    """
    expense = Expense.objects.select_related("expense_category").filter(id=expense_id).first()
    if not expense:
        raise BusinessRuleViolation(f"Expense {expense_id} not found.")

    if user and not can(user, "expenses:write", branch_id=expense.branch_id):
        raise PermissionDeniedError(f"Permission expenses:write required in branch {expense.branch_id}.")

    if expense.status != ExpenseStatus.DRAFT:
        raise BusinessRuleViolation(
            f"Expense {expense.expense_no} is not in draft status (found: {expense.status})."
        )

    # Closed-period rule
    check_closed_financial_period(expense.company_id, expense.expense_date)

    with transaction.atomic():
        expense.status = ExpenseStatus.SUBMITTED
        expense.updated_by = getattr(user, "id", user)
        expense.save(update_fields=["status", "updated_by", "updated_at"])

        # Check expense controls (flags anomalies without blocking)
        check_expense_controls(expense)

        # Check approval rule
        if has_applicable_rule(expense.company_id, "expense", expense.amount):
            submit_for_approval(
                company_id=expense.company_id,
                branch_id=expense.branch_id,
                document_type="expense",
                document_id=expense.id,
                amount=expense.amount,
                requested_by=user,
            )
        else:
            # Auto-approve
            handle_missing_approval_rule(
                company_id=expense.company_id,
                branch_id=expense.branch_id,
                document_type="expense",
                document_id=expense.id,
                amount=expense.amount,
                requested_by=user,
            )
            expense.status = ExpenseStatus.APPROVED
            expense.save(update_fields=["status", "updated_at"])

            if expense.driver_advance_id:
                refresh_advance_settlement(expense.driver_advance_id)

            from core.events import publish

            e_id = expense.id
            transaction.on_commit(lambda: publish("expense_approved", expense_id=e_id))

    return expense


def reconcile_expense(expense_id: uuid.UUID, user: Any = None) -> Expense:
    """
    Reconciles an approved expense.
    Requires 'expenses:reconcile'.
    Refreshes advance settlement if linked.
    """
    expense = Expense.objects.filter(id=expense_id).first()
    if not expense:
        raise BusinessRuleViolation(f"Expense {expense_id} not found.")

    if user and not can(user, "expenses:reconcile"):
        raise PermissionDeniedError("Permission expenses:reconcile required.")

    if expense.status != ExpenseStatus.APPROVED:
        raise BusinessRuleViolation(
            f"Expense {expense.expense_no} cannot be reconciled (status: {expense.status}; required: approved)."
        )

    # Closed-period check
    check_closed_financial_period(expense.company_id, expense.expense_date)

    with transaction.atomic():
        user_id = getattr(user, "id", user)
        expense.status = ExpenseStatus.RECONCILED
        expense.reconciled_at = timezone.now()
        expense.reconciled_by_id = user_id
        expense.updated_by = user_id
        expense.save(update_fields=["status", "reconciled_at", "reconciled_by", "updated_by", "updated_at"])

        if expense.driver_advance_id:
            refresh_advance_settlement(expense.driver_advance_id)

    return expense
