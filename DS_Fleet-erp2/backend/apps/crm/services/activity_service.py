import uuid
from django.db import transaction
from django.utils import timezone
from core.exceptions import BusinessRuleViolation, NotFoundError
from apps.platform.models import AuditLog
from apps.crm.models.activity import Activity, ActivityStatus
from apps.crm.models.lead import Lead
from apps.crm.utils import get_user_company, parse_dubai_datetime


def create_activity(data: dict, user=None) -> Activity:
    subject = data.get("subject", "").strip()
    if not subject:
        raise BusinessRuleViolation("Subject is required for activity.")

    assigned_to_id = data.get("assigned_to_id") or data.get("assigned_to")
    if not assigned_to_id and user and getattr(user, "is_authenticated", False):
        assigned_to_id = user.id

    lead_id = data.get("lead_id")
    customer_id = data.get("customer_id")
    user_company = get_user_company(user)
    company_id = data.get("company_id") or (user_company.id if user_company else None)
    if not company_id and lead_id:
        lead = Lead.objects.filter(id=lead_id).first()
        if lead and lead.company_id:
            company_id = lead.company_id

    with transaction.atomic():
        act = Activity.objects.create(
            lead_id=lead_id,
            customer_id=customer_id,
            activity_type=data.get("activity_type", "Call"),
            subject=subject,
            due_at=parse_dubai_datetime(data.get("due_at")),
            assigned_to_id=assigned_to_id,
            notes=data.get("notes", ""),
            status=data.get("status", ActivityStatus.OPEN),
            company_id=company_id,
            created_by=user.id if user and getattr(user, "is_authenticated", False) else None,
            updated_by=user.id if user and getattr(user, "is_authenticated", False) else None,
        )

        due_str = act.due_at.isoformat() if hasattr(act.due_at, "isoformat") else str(act.due_at) if act.due_at else None
        AuditLog.objects.create(
            company=act.company,
            branch=act.lead.branch if act.lead else None,
            user=user if user and getattr(user, "is_authenticated", False) else None,
            action="create",
            entity_type=f"Activity – {act.subject}",
            entity_id=act.id,
            new_values={
                "activity_type": act.activity_type,
                "subject": act.subject,
                "due_at": due_str,
                "status": act.status,
            },
        )

    return act


def update_activity(activity_id: uuid.UUID, data: dict, user=None) -> Activity:
    act = Activity.objects.filter(id=activity_id).first()
    if not act:
        raise NotFoundError(f"Activity {activity_id} not found.")

    old_values = {
        "subject": act.subject,
        "status": act.status,
        "due_at": act.due_at.isoformat() if hasattr(act.due_at, "isoformat") else str(act.due_at) if act.due_at else None,
        "notes": act.notes,
    }

    if "subject" in data:
        act.subject = data["subject"].strip()
    if "activity_type" in data:
        act.activity_type = data["activity_type"]
    if "due_at" in data:
        act.due_at = parse_dubai_datetime(data["due_at"])
    if "assigned_to_id" in data or "assigned_to" in data:
        act.assigned_to_id = data.get("assigned_to_id") or data.get("assigned_to")
    if "notes" in data:
        act.notes = data["notes"]
    if "status" in data:
        new_status = data["status"]
        if new_status == ActivityStatus.DONE and act.status != ActivityStatus.DONE:
            act.status = ActivityStatus.DONE
            act.completed_at = timezone.now()
            act.completed_by = user if user and getattr(user, "is_authenticated", False) else None
        elif new_status == ActivityStatus.OPEN and act.status != ActivityStatus.OPEN:
            act.status = ActivityStatus.OPEN
            act.completed_at = None
            act.completed_by = None
        else:
            act.status = new_status

    if user and getattr(user, "is_authenticated", False):
        act.updated_by = user.id

    with transaction.atomic():
        act.save()

        new_due_str = act.due_at.isoformat() if hasattr(act.due_at, "isoformat") else str(act.due_at) if act.due_at else None
        AuditLog.objects.create(
            company=act.company,
            branch=act.lead.branch if act.lead else None,
            user=user if user and getattr(user, "is_authenticated", False) else None,
            action="update",
            entity_type=f"Activity – {act.subject}",
            entity_id=act.id,
            old_values=old_values,
            new_values={
                "subject": act.subject,
                "status": act.status,
                "due_at": new_due_str,
                "notes": act.notes,
            },
        )

    return act


def delete_activity(activity_id: uuid.UUID, user=None) -> None:
    act = Activity.objects.filter(id=activity_id).first()
    if not act:
        raise NotFoundError(f"Activity {activity_id} not found.")

    with transaction.atomic():
        AuditLog.objects.create(
            company=act.company,
            branch=act.lead.branch if act.lead else None,
            user=user if user and getattr(user, "is_authenticated", False) else None,
            action="delete",
            entity_type=f"Activity – {act.subject}",
            entity_id=act.id,
            old_values={"subject": act.subject, "status": act.status},
        )
        act.delete()
