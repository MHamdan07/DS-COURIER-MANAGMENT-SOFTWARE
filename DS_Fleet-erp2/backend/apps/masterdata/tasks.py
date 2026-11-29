import logging
from celery import shared_task
from apps.masterdata.services.document_service import (
    check_expiring_documents,
    refresh_document_status,
)

logger = logging.getLogger(__name__)


@shared_task(name="apps.masterdata.tasks.refresh_document_status_task")
def refresh_document_status_task():
    """
    Periodic task to mark expired documents (valid -> expired when expiry_date < today).
    """
    updated_count = refresh_document_status()
    logger.info(f"Refreshed document status: {updated_count} documents marked expired.")
    return updated_count


@shared_task(name="apps.masterdata.tasks.check_expiring_documents_task")
def check_expiring_documents_task():
    """
    Periodic task to check documents approaching expiry and dispatch alert notifications.
    Enforces that 'document_expiring' alert is sent at most once per document per 7 days,
    checked against existing notifications.
    """
    import datetime
    from django.utils import timezone
    from apps.masterdata.models import Document
    from apps.platform.models import Notification
    from apps.platform.services.notification_service import notify_role

    today = timezone.now().date()
    cutoff = timezone.now() - datetime.timedelta(days=7)

    valid_docs = Document.objects.filter(
        status="valid",
        expiry_date__isnull=False,
        expiry_date__gte=today,
    ).select_related("document_type")

    alerts_sent = 0
    for doc in valid_docs:
        alert_days = doc.document_type.alert_days_before or 30
        threshold_date = today + datetime.timedelta(days=alert_days)

        if doc.expiry_date <= threshold_date:
            already_sent = Notification.objects.filter(
                entity_type="document",
                entity_id=doc.id,
                alert_type__code="document_expiring",
                created_at__gte=cutoff,
            ).exists()
            if already_sent:
                continue

            days_left = (doc.expiry_date - today).days
            title = f"Document Expiring: {doc.document_type.name}"
            msg = (
                f"{doc.document_type.name} ({doc.document_no or doc.file_name or doc.id}) "
                f"for {doc.entity_type} expires in {days_left} day(s) on {doc.expiry_date}."
            )
            notifs = notify_role(
                alert_type_code="document_expiring",
                company_id=doc.company_id,
                branch_id=None,
                title=title,
                message=msg,
                entity_type="document",
                entity_id=doc.id,
            )
            if notifs:
                alerts_sent += len(notifs)

    logger.info(f"Checked expiring documents: {alerts_sent} alert notifications dispatched.")
    return alerts_sent
