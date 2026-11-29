from decimal import Decimal
import uuid
from django.db import transaction
from django.db.models import F, Sum
from core.exceptions import BusinessRuleViolation, NotFoundError
from apps.platform.services.approval_service import (
    handle_missing_approval_rule,
    has_applicable_rule,
    submit_for_approval,
)
from apps.platform.services.number_sequence_service import get_next_number
from apps.maintenance.models import (
    MaintenanceJob,
    MaintenanceJobStatus,
    Part,
    PurchaseRequest,
    PurchaseRequestLine,
    PurchaseRequestStatus,
    Requisition,
    RequisitionLine,
    RequisitionStatus,
    StockBalance,
    StockLocation,
    StockMovement,
    StockMovementType,
)
from .job_service import recalc_maintenance_costs
from .utils import get_user_uuid


def post_stock_movement(
    part_id: uuid.UUID,
    stock_location_id: uuid.UUID,
    movement_type: str,
    quantity: Decimal,
    unit_cost: Decimal | None = None,
    maintenance_job_id: uuid.UUID | None = None,
    requisition_id: uuid.UUID | None = None,
    purchase_request_id: uuid.UUID | None = None,
    reason: str | None = None,
    vehicle_id: uuid.UUID | None = None,
    user=None,
) -> StockMovement:
    part = Part.objects.filter(id=part_id).first()
    if not part:
        raise NotFoundError(f"Part {part_id} not found.")

    location = StockLocation.objects.filter(id=stock_location_id).first()
    if not location:
        raise NotFoundError(f"Stock location {stock_location_id} not found.")

    if part.company_id != location.company_id:
        raise BusinessRuleViolation(
            f"Part company {part.company_id} does not match stock location company {location.company_id}."
        )

    if movement_type in [StockMovementType.ADJUSTMENT, StockMovementType.SCRAP]:
        if not reason or not reason.strip():
            raise BusinessRuleViolation(f"Reason is required for {movement_type} stock movement.")
        if user is not None:
            from core.permissions import can
            from core.exceptions import PermissionDeniedError
            if not can(user, "inventory:adjust", branch_id=location.branch_id):
                raise PermissionDeniedError("inventory:adjust permission required for adjustment/scrap.")

    target_vehicle_id = vehicle_id
    if maintenance_job_id:
        job = MaintenanceJob.objects.filter(id=maintenance_job_id).first()
        if not job:
            raise NotFoundError(f"Maintenance job {maintenance_job_id} not found.")
        if job.status not in [MaintenanceJobStatus.APPROVED, MaintenanceJobStatus.IN_PROGRESS]:
            raise BusinessRuleViolation(
                f"Stock movement cannot be linked to job {job.job_card_no} in status {job.status} (must be approved or in_progress)."
            )
        target_vehicle_id = job.vehicle_id

    with transaction.atomic():
        # Lock or initialize stock balance
        balance, _ = StockBalance.objects.get_or_create(
            part=part,
            stock_location=location,
            defaults={"quantity_on_hand": Decimal("0.000"), "average_unit_cost": Decimal("0.0000")},
        )
        balance = StockBalance.objects.select_for_update().get(id=balance.id)

        qty_on_hand = balance.quantity_on_hand
        avg_cost = balance.average_unit_cost

        if movement_type == StockMovementType.RECEIPT:
            if quantity <= 0:
                raise BusinessRuleViolation("Receipt quantity must be positive.")
            if unit_cost is None or unit_cost < 0:
                raise BusinessRuleViolation("Valid non-negative unit_cost required for stock receipt.")

            actual_unit_cost = unit_cost
            new_qty = qty_on_hand + quantity
            if new_qty > 0:
                new_avg = round(((qty_on_hand * avg_cost) + (quantity * unit_cost)) / new_qty, 4)
            else:
                new_avg = unit_cost

        elif movement_type in [StockMovementType.ISSUE, StockMovementType.SCRAP]:
            if quantity <= 0:
                raise BusinessRuleViolation(f"Quantity for {movement_type} must be positive.")
            if quantity > qty_on_hand:
                raise BusinessRuleViolation(
                    f"Insufficient stock on hand ({qty_on_hand} available, {quantity} requested)."
                )

            actual_unit_cost = avg_cost
            new_qty = qty_on_hand - quantity
            new_avg = avg_cost

        elif movement_type == StockMovementType.RETURN:
            if quantity <= 0:
                raise BusinessRuleViolation("Return quantity must be positive.")

            actual_unit_cost = avg_cost
            new_qty = qty_on_hand + quantity
            new_avg = avg_cost

        elif movement_type == StockMovementType.ADJUSTMENT:
            if quantity == 0:
                raise BusinessRuleViolation("Adjustment quantity cannot be zero.")
            if quantity < 0:
                if abs(quantity) > qty_on_hand:
                    raise BusinessRuleViolation(
                        f"Negative adjustment {abs(quantity)} exceeds quantity on hand {qty_on_hand}."
                    )
                actual_unit_cost = avg_cost
                new_qty = qty_on_hand + quantity
                new_avg = avg_cost
            else:
                adj_cost = unit_cost if unit_cost is not None else avg_cost
                actual_unit_cost = adj_cost
                new_qty = qty_on_hand + quantity
                if new_qty > 0:
                    new_avg = round(((qty_on_hand * avg_cost) + (quantity * adj_cost)) / new_qty, 4)
                else:
                    new_avg = adj_cost
        else:
            raise BusinessRuleViolation(f"Unknown stock movement type: {movement_type}.")

        balance.quantity_on_hand = new_qty
        balance.average_unit_cost = new_avg
        balance.updated_by = get_user_uuid(user)
        balance.save(update_fields=["quantity_on_hand", "average_unit_cost", "updated_by", "updated_at"])

        movement_no = get_next_number(
            company_id=part.company_id,
            branch_id=location.branch_id,
            document_type="stock_movement",
        )

        user_id = get_user_uuid(user)
        movement = StockMovement.objects.create(
            company=part.company,
            movement_no=movement_no,
            part=part,
            stock_location=location,
            movement_type=movement_type,
            quantity=quantity,
            unit_cost=actual_unit_cost,
            maintenance_job_id=maintenance_job_id,
            vehicle_id=target_vehicle_id,
            requisition_id=requisition_id,
            purchase_request_id=purchase_request_id,
            reason=reason,
            moved_by_id=user_id,
            created_by=user_id,
            updated_by=user_id,
        )

        if maintenance_job_id:
            recalc_maintenance_costs(maintenance_job_id)

        from core.events import publish

        m_id = movement.id
        transaction.on_commit(lambda: publish("stock_movement_posted", movement_id=m_id))

    return movement


def submit_requisition(requisition_id: uuid.UUID, user=None) -> Requisition:
    with transaction.atomic():
        req = Requisition.objects.select_for_update().filter(id=requisition_id).first()
        if not req:
            raise NotFoundError(f"Requisition {requisition_id} not found.")

        if req.status != RequisitionStatus.DRAFT:
            raise BusinessRuleViolation(
                f"Requisition {req.requisition_no} is not in draft status (found: {req.status})."
            )

        if not req.lines.exists():
            raise BusinessRuleViolation(f"Requisition {req.requisition_no} has no lines.")

        has_rule = has_applicable_rule(req.company_id, "requisition", Decimal(0))
        if has_rule:
            req.status = RequisitionStatus.SUBMITTED
            submit_for_approval(
                company_id=req.company_id,
                branch_id=req.branch_id,
                document_type="requisition",
                document_id=req.id,
                amount=Decimal(0),
                requested_by=user,
            )
        else:
            handle_missing_approval_rule(
                company_id=req.company_id,
                branch_id=req.branch_id,
                document_type="requisition",
                document_id=req.id,
                amount=Decimal(0),
                requested_by=user,
            )
            req.status = RequisitionStatus.APPROVED

        req.updated_by = get_user_uuid(user)
        req.save(update_fields=["status", "updated_by", "updated_at"])

    return req


def issue_requisition(
    requisition_id: uuid.UUID,
    lines_data: list[dict],
    user=None,
) -> Requisition:
    with transaction.atomic():
        req = Requisition.objects.select_for_update().filter(id=requisition_id).first()
        if not req:
            raise NotFoundError(f"Requisition {requisition_id} not found.")

        if req.status != RequisitionStatus.APPROVED:
            raise BusinessRuleViolation(
                f"Requisition {req.requisition_no} cannot be issued (status: {req.status}; required: approved)."
            )

        for item in lines_data:
            line_id = item.get("requisition_line_id")
            qty = Decimal(str(item.get("quantity", "0")))

            if qty <= 0:
                raise BusinessRuleViolation("Issue quantity must be greater than zero.")

            line = RequisitionLine.objects.select_for_update().filter(
                id=line_id, requisition=req
            ).first()
            if not line:
                raise NotFoundError(f"Requisition line {line_id} not found on requisition {req.requisition_no}.")

            if line.quantity_issued + qty > line.quantity_requested:
                raise BusinessRuleViolation(
                    f"Issued quantity ({line.quantity_issued} + {qty}) exceeds requested quantity ({line.quantity_requested}) on line {line.id}."
                )

            post_stock_movement(
                part_id=line.part_id,
                stock_location_id=req.stock_location_id,
                movement_type=StockMovementType.ISSUE,
                quantity=qty,
                maintenance_job_id=req.maintenance_job_id,
                requisition_id=req.id,
                reason=f"Requisition Issue: {req.requisition_no}",
                user=user,
            )

            line.quantity_issued += qty
            line.updated_by = get_user_uuid(user)
            line.save(update_fields=["quantity_issued", "updated_by", "updated_at"])

        # Check if all lines are fully issued
        all_issued = not RequisitionLine.objects.filter(
            requisition=req,
            quantity_issued__lt=F("quantity_requested"),
        ).exists()

        if all_issued:
            req.status = RequisitionStatus.ISSUED
            req.updated_by = get_user_uuid(user)
            req.save(update_fields=["status", "updated_by", "updated_at"])

    return req


def submit_purchase_request(pr_id: uuid.UUID, user=None) -> PurchaseRequest:
    with transaction.atomic():
        pr = PurchaseRequest.objects.select_for_update().filter(id=pr_id).first()
        if not pr:
            raise NotFoundError(f"Purchase request {pr_id} not found.")

        if pr.status != PurchaseRequestStatus.DRAFT:
            raise BusinessRuleViolation(
                f"Purchase request {pr.pr_no} is not in draft status (found: {pr.status})."
            )

        lines = pr.lines.all()
        if not lines.exists():
            raise BusinessRuleViolation(f"Purchase request {pr.pr_no} has no lines.")

        total = sum((line.quantity * line.unit_cost for line in lines), Decimal("0.00"))
        pr.total_amount = round(total, 2)

        has_rule = has_applicable_rule(pr.company_id, "purchase", pr.total_amount)
        if has_rule:
            pr.status = PurchaseRequestStatus.SUBMITTED
            submit_for_approval(
                company_id=pr.company_id,
                branch_id=pr.branch_id,
                document_type="purchase",
                document_id=pr.id,
                amount=pr.total_amount,
                requested_by=user,
            )
        else:
            handle_missing_approval_rule(
                company_id=pr.company_id,
                branch_id=pr.branch_id,
                document_type="purchase",
                document_id=pr.id,
                amount=pr.total_amount,
                requested_by=user,
            )
            pr.status = PurchaseRequestStatus.APPROVED

        pr.updated_by = get_user_uuid(user)
        pr.save(update_fields=["status", "total_amount", "updated_by", "updated_at"])

    return pr


def receive_purchase_request(
    pr_id: uuid.UUID,
    stock_location_id: uuid.UUID,
    lines_data: list[dict],
    user=None,
) -> PurchaseRequest:
    with transaction.atomic():
        pr = PurchaseRequest.objects.select_for_update().filter(id=pr_id).first()
        if not pr:
            raise NotFoundError(f"Purchase request {pr_id} not found.")

        if pr.status != PurchaseRequestStatus.APPROVED:
            raise BusinessRuleViolation(
                f"Purchase request {pr.pr_no} cannot be received (status: {pr.status}; required: approved)."
            )

        loc = StockLocation.objects.filter(id=stock_location_id).first()
        if not loc:
            raise NotFoundError(f"Stock location {stock_location_id} not found.")

        if loc.company_id != pr.company_id:
            raise BusinessRuleViolation("Stock location company does not match purchase request company.")

        for item in lines_data:
            line_id = item.get("purchase_request_line_id")
            qty = Decimal(str(item.get("quantity", "0")))
            custom_cost = item.get("unit_cost")

            if qty <= 0:
                raise BusinessRuleViolation("Received quantity must be positive.")

            line = PurchaseRequestLine.objects.filter(id=line_id, purchase_request=pr).first()
            if not line:
                raise NotFoundError(f"Line {line_id} not found on purchase request {pr.pr_no}.")

            unit_cost = (
                Decimal(str(custom_cost))
                if custom_cost is not None
                else line.unit_cost
            )

            post_stock_movement(
                part_id=line.part_id,
                stock_location_id=loc.id,
                movement_type=StockMovementType.RECEIPT,
                quantity=qty,
                unit_cost=unit_cost,
                purchase_request_id=pr.id,
                reason=f"PR Receipt: {pr.pr_no}",
                user=user,
            )

        pr.status = PurchaseRequestStatus.RECEIVED
        pr.updated_by = get_user_uuid(user)
        pr.save(update_fields=["status", "updated_by", "updated_at"])

    return pr


def get_low_stock(company_id: uuid.UUID):
    """
    Returns parts whose total quantity on hand across all stock locations
    is strictly below the min_stock_level.
    """
    parts = (
        Part.objects.filter(company_id=company_id, status="active")
        .annotate(total_on_hand=Sum("stock_balances__quantity_on_hand"))
        .filter(models.Q(total_on_hand__lt=F("min_stock_level")) | models.Q(total_on_hand__isnull=True))
    )
    return parts
