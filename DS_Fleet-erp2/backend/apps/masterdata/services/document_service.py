import datetime
import uuid
from django.db import transaction
from django.utils import timezone
from core.exceptions import BusinessRuleViolation
from apps.platform.services.notification_service import notify_role
from apps.masterdata.models import Document, DocumentType


def record_document(
    company_id: uuid.UUID,
    document_type_code: str,
    entity_type: str,
    entity_id: uuid.UUID,
    document_no: str | None = None,
    issue_date: datetime.date | None = None,
    expiry_date: datetime.date | None = None,
    file_url: str | None = None,
    file_name: str | None = None,
    uploaded_by_id: uuid.UUID | None = None,
    user=None,
) -> Document:
    """
    Records a document record (storing file_url/file_name without file upload).
    Validates date ranges and mandatory expiry dates according to document type.
    """
    doc_type = DocumentType.objects.filter(code=document_type_code).first()
    if not doc_type:
        raise BusinessRuleViolation(f"Document type '{document_type_code}' not found.")

    if doc_type.requires_expiry and not expiry_date:
        raise BusinessRuleViolation(
            f"Document type '{doc_type.name}' requires an expiry date."
        )

    if issue_date and expiry_date and expiry_date < issue_date:
        raise BusinessRuleViolation("Document expiry date cannot be earlier than issue date.")

    now_date = timezone.now().date()
    initial_status = "expired" if (expiry_date and expiry_date < now_date) else "valid"

    uploader_id = uploaded_by_id or (getattr(user, "id", None) if user else None)

    doc = Document.objects.create(
        company_id=company_id,
        document_type=doc_type,
        entity_type=entity_type,
        entity_id=entity_id,
        document_no=document_no,
        issue_date=issue_date,
        expiry_date=expiry_date,
        file_url=file_url,
        file_name=file_name,
        status=initial_status,
        uploaded_by_id=uploader_id,
    )
    return doc


def refresh_document_status() -> int:
    """
    Marks all documents whose expiry_date < today as 'expired'.
    Returns the count of updated records.
    """
    today = timezone.now().date()
    updated = Document.objects.filter(
        status="valid",
        expiry_date__lt=today,
    ).update(status="expired", updated_at=timezone.now())
    return updated


def check_expiring_documents() -> int:
    """
    Finds active documents approaching expiry within their document type's
    alert_days_before window and dispatches 'document_expiring' alert notifications.
    Returns the count of dispatched alerts.
    """
    today = timezone.now().date()
    # Query valid documents that have an expiry_date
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

    return alerts_sent
