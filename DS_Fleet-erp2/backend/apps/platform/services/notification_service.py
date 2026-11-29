import uuid
from django.db.models import Q
from django.utils import timezone
from apps.platform.models import AlertType, Notification, UserRoleAssignment


def notify_role(
    alert_type_code: str,
    company_id: uuid.UUID,
    branch_id: uuid.UUID | None,
    title: str,
    message: str | None,
    entity_type: str | None = None,
    entity_id: uuid.UUID | None = None,
) -> list[Notification]:
    """
    Dispatches notifications to all active users with the recipient role
    configured on the alert type within the target company/branch.
    Do nothing if alert type is disabled or not found.
    """
    alert_type = AlertType.objects.filter(code=alert_type_code, is_enabled=True).first()
    if not alert_type or not alert_type.recipient_role_id:
        return []

    now = timezone.now().date()
    assignments = UserRoleAssignment.objects.filter(
        company_id=company_id,
        role_id=alert_type.recipient_role_id,
        valid_from__lte=now,
    ).filter(
        Q(valid_to__isnull=True) | Q(valid_to__gte=now)
    )

    if branch_id is not None:
        assignments = assignments.filter(
            Q(branch_id__isnull=True) | Q(branch_id=branch_id)
        )

    user_ids = assignments.values_list("user_id", flat=True).distinct()
    created_notifications = []

    for user_id in user_ids:
        notif = Notification.objects.create(
            user_id=user_id,
            alert_type=alert_type,
            title=title,
            message=message,
            entity_type=entity_type,
            entity_id=entity_id,
            channel="web",
        )
        created_notifications.append(notif)

    return created_notifications
