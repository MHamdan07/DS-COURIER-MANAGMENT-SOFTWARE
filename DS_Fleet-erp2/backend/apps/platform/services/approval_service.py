from decimal import Decimal
import logging
from typing import Any
import uuid
from django.db import transaction
from django.db.models import Q
from django.utils import timezone
from core.exceptions import BusinessRuleViolation, PermissionDeniedError
from apps.platform.models import (
    ApprovalRequest,
    ApprovalRule,
    ApprovalStep,
    Notification,
    UserRoleAssignment,
)

logger = logging.getLogger(__name__)


# Registry: document_type -> callable(approval_request, actor)
_POST_DECISION_HANDLERS = {}


def register_approval_handler(document_type: str, handler):
    """
    Registers a callback function to handle post-approval / post-rejection
    state transitions on the target document.
    Handler signature: handler(request: ApprovalRequest, actor)
    """
    _POST_DECISION_HANDLERS[document_type] = handler


DOCUMENT_TYPE_LABELS = {
    "rrr": "RRR",
    "fuel": "Fuel",
    "fuel_txn": "Fuel Transaction",
    "fuel_transaction": "Fuel Transaction",
    "expense": "Expense",
    "invoice": "Invoice",
    "vendor_invoice": "Vendor Invoice",
    "job_card": "Maintenance Job Card",
    "maintenance": "Maintenance Job Card",
    "maintenance_job": "Maintenance Job Card",
    "dispatch": "Dispatch",
    "job": "Job",
    "credit_note": "Credit Note",
    "debit_note": "Debit Note",
    "notes": "Credit/Debit Note",
    "note": "Credit/Debit Note",
    "trip": "Trip",
    "advance": "Salary Advance",
    "purchase": "Purchase Request",
    "purchase_request": "Purchase Request",
    "requisition": "Requisition",
    "incentive": "Incentive",
}


def get_user_display_name(user_or_id) -> str:
    if not user_or_id:
        return "System"
    from apps.platform.models import User

    if isinstance(user_or_id, User):
        return user_or_id.full_name or user_or_id.email or "User"
    try:
        user = User.objects.filter(id=user_or_id).first()
        if user:
            return user.full_name or user.email or "User"
    except Exception:
        pass
    return "User"


def get_document_display_info(document_type: str, document_id) -> tuple[str, str]:
    """
    Returns (human_label, human_number) for a document.
    E.g. ('RRR', 'HQ-RRR-0001') or ('Fuel Transaction', 'HQ-FUEL-0003').
    """
    label = DOCUMENT_TYPE_LABELS.get(document_type, document_type.replace("_", " ").title())
    doc_no = ""

    if document_id:
        try:
            if document_type == "rrr":
                from apps.operations.models.requisition import RRR
                doc = RRR.objects.filter(id=document_id).only("rrr_no").first()
                if doc:
                    doc_no = doc.rrr_no
            elif document_type in ("fuel", "fuel_txn", "fuel_transaction"):
                from apps.costs.models.fuel import FuelTransaction
                doc = FuelTransaction.objects.filter(id=document_id).only("fuel_no").first()
                if doc:
                    doc_no = doc.fuel_no
            elif document_type == "expense":
                from apps.costs.models.expenses import Expense
                doc = Expense.objects.filter(id=document_id).only("expense_no").first()
                if doc:
                    doc_no = doc.expense_no
            elif document_type == "invoice":
                from apps.billing.models.invoice import Invoice
                doc = Invoice.objects.filter(id=document_id).only("invoice_no").first()
                if doc:
                    doc_no = doc.invoice_no
            elif document_type in ("job_card", "maintenance_job", "maintenance"):
                from apps.maintenance.models.job import MaintenanceJobCard
                doc = MaintenanceJobCard.objects.filter(id=document_id).only("job_card_no").first()
                if doc:
                    doc_no = doc.job_card_no
            elif document_type == "job":
                from apps.operations.models.job import Job
                doc = Job.objects.filter(id=document_id).only("job_no").first()
                if doc:
                    doc_no = doc.job_no
            elif document_type == "trip":
                from apps.operations.models.trip import Trip
                doc = Trip.objects.filter(id=document_id).only("trip_no").first()
                if doc:
                    doc_no = doc.trip_no
            elif document_type in ("credit_note", "debit_note", "notes", "note"):
                from apps.billing.models.note import Note
                doc = Note.objects.filter(id=document_id).only("note_no").first()
                if doc:
                    doc_no = doc.note_no
            elif document_type == "advance":
                from apps.costs.models.expenses import SalaryAdvance
                doc = SalaryAdvance.objects.filter(id=document_id).only("advance_no").first()
                if doc:
                    doc_no = doc.advance_no
            elif document_type in ("purchase", "purchase_request"):
                from apps.maintenance.models.inventory import PurchaseRequest
                doc = PurchaseRequest.objects.filter(id=document_id).only("pr_no").first()
                if doc:
                    doc_no = doc.pr_no
            elif document_type == "requisition":
                from apps.maintenance.models.inventory import Requisition
                doc = Requisition.objects.filter(id=document_id).only("requisition_no").first()
                if doc:
                    doc_no = doc.requisition_no
            elif document_type == "incentive":
                from apps.costs.models.expenses import Incentive
                doc = Incentive.objects.filter(id=document_id).first()
                if doc:
                    doc_no = f"INC-{str(doc.id)[:8].upper()}"
        except Exception as exc:
            logger.debug("Failed resolving document display info for %s %s: %s", document_type, document_id, exc)

    return label, doc_no


def get_applicable_rules(company_id: uuid.UUID, document_type: str, amount: Decimal):
    """
    Returns active approval rules for the company and document type
    where min_amount <= amount and (max_amount is NULL or max_amount >= amount),
    ordered by level ascending.
    """
    return ApprovalRule.objects.filter(
        company_id=company_id,
        document_type=document_type,
        status="active",
        min_amount__lte=amount,
    ).filter(
        Q(max_amount__isnull=True) | Q(max_amount__gte=amount)
    ).order_by("level")


def has_applicable_rule(company_id: uuid.UUID, document_type: str, amount: Decimal) -> bool:
    """
    Helper checking if any approval rule applies.
    Callers can use this to auto-approve when no rule exists.
    """
    return get_applicable_rules(company_id, document_type, amount).exists()


def handle_missing_approval_rule(
    company_id: uuid.UUID,
    branch_id: uuid.UUID | None,
    document_type: str,
    document_id: uuid.UUID,
    amount: Decimal = Decimal("0.00"),
    requested_by: Any = None,
) -> None:
    """
    Handles auto-approval when no active approval rule matches for a document (#owner decision):
    1. Records an operational exception of type "no_approval_rule" (label: "No Approval Rule")
       linked to the document.
    2. Notifies users who can manage approval rules (permission 'approvals:write')
       once per document type per day.
    3. Writes an audit log entry with action='approve' and actor='System' (user=None).
    """
    from apps.operations.models import (
        ExceptionDetectedBy,
        ExceptionSourceModule,
        ExceptionType,
        OperationException,
    )
    from apps.platform.models import AuditLog, Notification, RolePermission, User, UserRoleAssignment

    # 1. Create or ensure open operational exception
    doc_source_module_map = {
        "fuel": ExceptionSourceModule.FUEL,
        "fuel_txn": ExceptionSourceModule.FUEL,
        "fuel_transaction": ExceptionSourceModule.FUEL,
        "expense": ExceptionSourceModule.EXPENSE,
        "incentive": ExceptionSourceModule.EXPENSE,
        "invoice": ExceptionSourceModule.BILLING,
        "credit_note": ExceptionSourceModule.BILLING,
        "debit_note": ExceptionSourceModule.BILLING,
        "notes": ExceptionSourceModule.BILLING,
        "note": ExceptionSourceModule.BILLING,
        "job_card": ExceptionSourceModule.MAINTENANCE,
        "maintenance": ExceptionSourceModule.MAINTENANCE,
        "maintenance_job": ExceptionSourceModule.MAINTENANCE,
        "purchase": ExceptionSourceModule.MAINTENANCE,
        "purchase_request": ExceptionSourceModule.MAINTENANCE,
        "requisition": ExceptionSourceModule.MAINTENANCE,
        "rrr": ExceptionSourceModule.OPERATIONS,
        "job": ExceptionSourceModule.OPERATIONS,
        "trip": ExceptionSourceModule.OPERATIONS,
        "dispatch": ExceptionSourceModule.OPERATIONS,
    }
    target_source_module = doc_source_module_map.get(document_type, ExceptionSourceModule.OPERATIONS)

    try:
        OperationException.objects.get_or_create(
            company_id=company_id,
            exception_type=ExceptionType.NO_APPROVAL_RULE,
            source_entity_type=document_type,
            source_entity_id=document_id,
            status="open",
            defaults={
                "branch_id": branch_id,
                "source_module": target_source_module,
                "detected_by": ExceptionDetectedBy.SYSTEM,
                "detected_at": timezone.now(),
            },
        )
    except Exception as exc:
        logger.error("Failed creating no_approval_rule exception for %s %s: %s", document_type, document_id, exc)

    # 2. Write AuditLog with actor as System (user=None)
    try:
        AuditLog.objects.create(
            company_id=company_id,
            branch_id=branch_id,
            user=None,
            action="approve",
            entity_type=document_type,
            entity_id=document_id,
            new_values={
                "auto_approved": True,
                "reason": "no_approval_rule_configured",
                "actor": "System",
                "amount": str(amount),
            },
        )
    except Exception as exc:
        logger.error("Failed creating auto-approval audit log for %s %s: %s", document_type, document_id, exc)

    # 3. Notify users who can manage approval rules once per document type per day
    try:
        today = timezone.now().date()
        daily_tag = f"missing_approval_rule_{document_type}"
        already_notified = Notification.objects.filter(
            entity_type=daily_tag,
            created_at__date=today,
        ).exists()

        if not already_notified:
            manage_roles = RolePermission.objects.filter(
                permission__code="approvals:write"
            ).values_list("role_id", flat=True)

            target_users = set(
                UserRoleAssignment.objects.filter(
                    company_id=company_id,
                    role_id__in=manage_roles,
                    valid_from__lte=today,
                ).filter(
                    Q(valid_to__isnull=True) | Q(valid_to__gte=today)
                ).values_list("user_id", flat=True)
            )

            super_admins = UserRoleAssignment.objects.filter(
                role__code="super_admin",
                valid_from__lte=today,
            ).filter(
                Q(valid_to__isnull=True) | Q(valid_to__gte=today)
            ).values_list("user_id", flat=True)
            target_users.update(super_admins)

            active_recipients = User.objects.filter(id__in=target_users, status="active")
            doc_title = document_type.replace("_", " ").title()
            title = f"No Approval Rule Configured: {doc_title}"
            message = (
                f"Documents of type '{doc_title}' are auto-approving because no active approval rule "
                f"matches. Please configure an approval rule for this document type."
            )

            for u in active_recipients:
                Notification.objects.create(
                    user=u,
                    title=title,
                    message=message,
                    entity_type=daily_tag,
                    entity_id=document_id,
                    channel="web",
                )
    except Exception as exc:
        logger.error("Failed notifying approval managers for %s: %s", document_type, exc)


def resolve_approver_user_ids(req: ApprovalRequest, rule: ApprovalRule) -> set[uuid.UUID]:
    """
    Resolves the set of eligible approver user IDs for a given approval rule and request,
    enforcing role/department/user specification, branch scope, and excluding the requester.
    """
    approvers = set()
    approver_type = getattr(rule, "approver_type", "role") or "role"
    if approver_type == "user":
        if rule.approver_user_id and str(rule.approver_user_id) != str(req.requested_by_id):
            approvers.add(rule.approver_user_id)
    elif approver_type == "department":
        from apps.platform.models import User
        qs = User.objects.filter(
            department_id=rule.approver_department_id,
            status="active",
            role_assignments__company_id=req.company_id,
        ).exclude(id=req.requested_by_id)
        if rule.approver_scope == "same_branch" and req.branch_id is not None:
            qs = qs.filter(Q(role_assignments__branch_id__isnull=True) | Q(role_assignments__branch_id=req.branch_id))
        approvers.update(qs.values_list("id", flat=True))
    else:  # "role"
        now = timezone.now().date()
        ura_qs = UserRoleAssignment.objects.filter(
            role_id=rule.approver_role_id,
            company_id=req.company_id,
            valid_from__lte=now,
        ).filter(
            Q(valid_to__isnull=True) | Q(valid_to__gte=now)
        ).exclude(user_id=req.requested_by_id)
        if rule.approver_scope == "same_branch" and req.branch_id is not None:
            ura_qs = ura_qs.filter(Q(branch_id__isnull=True) | Q(branch_id=req.branch_id))
        approvers.update(ura_qs.values_list("user_id", flat=True))
    return approvers


def submit_for_approval(
    company_id: uuid.UUID,
    branch_id: uuid.UUID | None,
    document_type: str,
    document_id: uuid.UUID,
    amount: Decimal,
    requested_by,
) -> ApprovalRequest:
    """
    Submits a document for multi-level approval and creates system notifications for initial approver(s).
    """
    rules = list(get_applicable_rules(company_id, document_type, amount))
    if not rules:
        raise BusinessRuleViolation(
            f"No active approval rule found for company {company_id}, "
            f"document_type '{document_type}', amount {amount}."
        )

    applicable_levels = [r.level for r in rules]
    min_level = min(applicable_levels)
    max_level = max(applicable_levels)

    requester_id = getattr(requested_by, "id", requested_by)

    approval_request = ApprovalRequest.objects.create(
        company_id=company_id,
        branch_id=branch_id,
        document_type=document_type,
        document_id=document_id,
        amount=amount,
        requested_by_id=requester_id,
        current_level=min_level,
        required_levels=max_level,
        status="pending",
    )

    # Notify initial approvers
    min_rule = next((r for r in rules if r.level == min_level), None)
    if min_rule:
        approver_ids = resolve_approver_user_ids(approval_request, min_rule)
        doc_label, doc_no = get_document_display_info(document_type, document_id)
        doc_ref = f"{doc_label} {doc_no}".strip()
        requester_name = get_user_display_name(requester_id)
        if document_type == "rrr":
            msg = f"{doc_ref} submitted by {requester_name} requires your approval (Level {min_level})."
        else:
            msg = f"{doc_ref} (Amount: {amount}) submitted by {requester_name} requires your approval (Level {min_level})."
        for approver_id in approver_ids:
            Notification.objects.create(
                user_id=approver_id,
                title=f"{doc_label} Approval Required",
                message=msg,
                entity_type=document_type,
                entity_id=document_id,
                channel="web",
            )

    return approval_request


def is_super_admin_user(user) -> bool:
    """
    Returns True if user is a Django superuser, has the 'super_admin' role, or is in the 'super_admin' group.
    """
    if not user:
        return False
    user_id = getattr(user, "id", user)
    if getattr(user, "is_superuser", False):
        return True
    if hasattr(user, "groups") and user.groups.filter(name="super_admin").exists():
        return True
    from apps.platform.models import UserRoleAssignment
    now = timezone.now().date()
    return UserRoleAssignment.objects.filter(
        user_id=user_id,
        role__code="super_admin",
        valid_from__lte=now,
    ).filter(
        Q(valid_to__isnull=True) | Q(valid_to__gte=now)
    ).exists()


def act_on_approval(
    request_id: uuid.UUID,
    action: str,
    comment: str | None = None,
    actor=None,
    self_override: bool = False,
    ip_address: str | None = None,
) -> ApprovalRequest:
    """
    Applies an action ('approved', 'rejected', 'returned') to an approval request.
    Enforces Maker != Checker, verifies role and branch scope, and advances state.
    """
    if action not in ["approved", "rejected", "returned"]:
        raise BusinessRuleViolation(
            f"Invalid approval action: '{action}'. Allowed: approved, rejected, returned."
        )

    actor_id = getattr(actor, "id", actor)

    with transaction.atomic():
        req = ApprovalRequest.objects.select_for_update().filter(id=request_id).first()
        if not req:
            raise BusinessRuleViolation(f"Approval request {request_id} not found.")

        if req.status != "pending":
            raise BusinessRuleViolation(f"Approval request is not pending (status: {req.status}).")

        # Maker != Checker rule: applies to everyone, EXCEPT super_admin with 'approvals:self_override' when explicitly requested
        if str(actor_id) == str(req.requested_by_id):
            from core.permissions import can
            if self_override and is_super_admin_user(actor) and can(actor, "approvals:self_override"):
                if not comment or not comment.strip():
                    raise BusinessRuleViolation(
                        "Self-approval override requires a non-empty override reason in comment."
                    )
                req.self_approved = True
                req.self_override_reason = comment.strip()
            else:
                raise PermissionDeniedError(
                    detail="Maker-checker violation: requester cannot approve, reject, or return their own request.",
                    code="MAKER_CHECKER_VIOLATION",
                )

        # Find rule matching current_level
        rule = (
            get_applicable_rules(req.company_id, req.document_type, req.amount)
            .filter(level=req.current_level)
            .first()
        )
        if not rule:
            raise BusinessRuleViolation(
                f"No approval rule found for level {req.current_level} and amount {req.amount}."
            )

        # Check actor authorization (super_admin role or Django superuser can approve any request)
        is_super = is_super_admin_user(actor)

        if not is_super:
            approver_type = getattr(rule, "approver_type", "role") or "role"
            if approver_type == "user":
                if str(actor_id) != str(rule.approver_user_id):
                    user_name = rule.approver_user.full_name if rule.approver_user else "designated user"
                    raise PermissionDeniedError(
                        detail=f"Actor is not the designated approver user '{user_name}' for level {req.current_level}.",
                        code="UNAUTHORIZED_APPROVER",
                    )
            elif approver_type == "department":
                actor_dept_id = getattr(actor, "department_id", None)
                if not actor_dept_id or actor_dept_id != rule.approver_department_id:
                    dept_name = rule.approver_department.name if rule.approver_department else "designated department"
                    raise PermissionDeniedError(
                        detail=f"Actor does not belong to the designated approver department '{dept_name}' for level {req.current_level}.",
                        code="UNAUTHORIZED_APPROVER",
                    )
            else:
                # approver_type == "role"
                now = timezone.now().date()
                ura_qs = UserRoleAssignment.objects.filter(
                    user_id=actor_id,
                    role_id=rule.approver_role_id,
                    company_id=req.company_id,
                    valid_from__lte=now,
                ).filter(
                    Q(valid_to__isnull=True) | Q(valid_to__gte=now)
                )

                if rule.approver_scope == "same_branch" and req.branch_id is not None:
                    ura_qs = ura_qs.filter(
                        Q(branch_id__isnull=True) | Q(branch_id=req.branch_id)
                    )

                if not ura_qs.exists():
                    role_name = rule.approver_role.name if rule.approver_role else "designated role"
                    raise PermissionDeniedError(
                        detail=f"Actor does not hold the required approver role '{role_name}' for level {req.current_level}.",
                        code="UNAUTHORIZED_APPROVER",
                    )

        # Record approval step
        approver_role = rule.approver_role if (rule and rule.approver_role) else None
        step_comment = comment
        if self_override and str(actor_id) == str(req.requested_by_id):
            actor_name = getattr(actor, "full_name", None) or getattr(actor, "email", str(actor))
            step_comment = f"Self-override by {actor_name}: {comment.strip()}"
            from apps.platform.models import AuditLog
            AuditLog.objects.create(
                company_id=req.company_id,
                user_id=actor_id,
                action="self_override",
                entity_type="approval_request",
                entity_id=req.id,
                old_values={},
                new_values={"self_override": True, "reason": comment.strip()},
                ip_address=ip_address,
            )

        ApprovalStep.objects.create(
            approval_request=req,
            level=req.current_level,
            approver_role=approver_role,
            acted_by_id=actor_id,
            action=action,
            comment=step_comment,
            acted_at=timezone.now(),
        )

        applicable_rules = list(get_applicable_rules(req.company_id, req.document_type, req.amount))
        applicable_levels = [r.level for r in applicable_rules]

        doc_label, doc_no = get_document_display_info(req.document_type, req.document_id)
        doc_ref = f"{doc_label} {doc_no}".strip()
        actor_name = get_user_display_name(actor)

        if action == "approved":
            # Next level = lowest applicable level greater than current_level (gaps allowed)
            higher_levels = [lvl for lvl in applicable_levels if lvl > req.current_level]
            if higher_levels:
                req.current_level = min(higher_levels)
                next_rule = next((r for r in applicable_rules if r.level == req.current_level), None)
                if next_rule:
                    next_approver_ids = resolve_approver_user_ids(req, next_rule)
                    if req.document_type == "rrr":
                        esc_msg = f"{doc_ref} approved by {actor_name} requires your approval at Level {req.current_level}."
                    else:
                        esc_msg = f"{doc_ref} (Amount: {req.amount}) approved by {actor_name} requires your approval at Level {req.current_level}."
                    for approver_id in next_approver_ids:
                        Notification.objects.create(
                            user_id=approver_id,
                            title=f"{doc_label} Approval Escalation (Level {req.current_level})",
                            message=esc_msg,
                            entity_type=req.document_type,
                            entity_id=req.document_id,
                            channel="web",
                        )
            else:
                req.status = "approved"
                req.closed_at = timezone.now()
                if req.requested_by_id:
                    note = f" Note: {comment.strip()}" if comment and comment.strip() else ""
                    if req.document_type == "rrr":
                        app_msg = f"{doc_ref} approved by {actor_name}.{note}"
                    else:
                        app_msg = f"{doc_ref} (Amount: {req.amount}) approved by {actor_name}.{note}"
                    Notification.objects.create(
                        user_id=req.requested_by_id,
                        title=f"{doc_label} Approved",
                        message=app_msg,
                        entity_type=req.document_type,
                        entity_id=req.document_id,
                        channel="web",
                    )

        elif action == "rejected":
            req.status = "rejected"
            req.closed_at = timezone.now()
            if req.requested_by_id:
                reason = f" Reason: {comment.strip()}" if comment and comment.strip() else ""
                if req.document_type == "rrr":
                    rej_msg = f"{doc_ref} rejected by {actor_name}.{reason}"
                else:
                    rej_msg = f"{doc_ref} (Amount: {req.amount}) rejected by {actor_name}.{reason}"
                Notification.objects.create(
                    user_id=req.requested_by_id,
                    title=f"{doc_label} Rejected",
                    message=rej_msg,
                    entity_type=req.document_type,
                    entity_id=req.document_id,
                    channel="web",
                )

        elif action == "returned":
            # Returned: status stays pending, resets to lowest applicable level
            req.status = "pending"
            req.current_level = min(applicable_levels)
            if req.requested_by_id:
                comments = f" Comments: {comment.strip()}" if comment and comment.strip() else ""
                if req.document_type == "rrr":
                    ret_msg = f"{doc_ref} returned by {actor_name} for revision.{comments}"
                else:
                    ret_msg = f"{doc_ref} (Amount: {req.amount}) returned by {actor_name} for revision.{comments}"
                Notification.objects.create(
                    user_id=req.requested_by_id,
                    title=f"{doc_label} Returned",
                    message=ret_msg,
                    entity_type=req.document_type,
                    entity_id=req.document_id,
                    channel="web",
                )

        req.save()

        # Trigger registered post-decision handler if status reached final outcome
        if req.status in ["approved", "rejected"]:
            handler = _POST_DECISION_HANDLERS.get(req.document_type)
            if handler:
                handler(req, actor)

        return req
