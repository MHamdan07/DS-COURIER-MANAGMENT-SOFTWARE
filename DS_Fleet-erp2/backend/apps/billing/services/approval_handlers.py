import logging
from typing import Any
import uuid
from django.utils import timezone
from apps.billing.models import CreditDebitNote, Invoice, InvoiceStatus, NoteStatus
from apps.billing.services.closed_period_guard import check_closed_financial_period
from apps.operations.services.job_service import mark_jobs_invoiced
from apps.platform.models import ApprovalRequest

logger = logging.getLogger(__name__)


def handle_invoice_approval_decision(req_or_doc: Any, *args: Any, **kwargs: Any) -> None:
    """
    Approval decision callback for invoices.
    Accepts ApprovalRequest instance (req, actor) or (request_id, decision, notes, user).
    approved -> invoice 'approved' and every job on its lines -> 'invoiced'.
    rejected -> back to 'draft'.
    """
    if isinstance(req_or_doc, ApprovalRequest):
        doc_id = req_or_doc.document_id
        decision = req_or_doc.status
        actor = args[0] if args else kwargs.get("actor") or kwargs.get("user")
    else:
        # Check if it's an ApprovalRequest ID
        app_req = ApprovalRequest.objects.filter(id=req_or_doc).first()
        if app_req:
            doc_id = app_req.document_id
            decision = args[0] if args else kwargs.get("decision", kwargs.get("status", app_req.status))
            actor = args[2] if len(args) > 2 else kwargs.get("user") or kwargs.get("actor")
        else:
            doc_id = getattr(req_or_doc, "id", req_or_doc)
            decision = args[0] if args else kwargs.get("decision", kwargs.get("status", "approved"))
            actor = args[2] if len(args) > 2 else kwargs.get("user") or kwargs.get("actor")

    invoice = Invoice.objects.filter(id=doc_id).first()
    if not invoice:
        logger.warning("Invoice approval handler references non-existent invoice %s", doc_id)
        return

    user_uid = getattr(actor, "id", None) if actor else None

    if decision == "approved":
        check_closed_financial_period(invoice.company_id, invoice.invoice_date)
        invoice.status = InvoiceStatus.APPROVED
        if user_uid:
            invoice.updated_by_id = user_uid
        invoice.save(update_fields=["status", "updated_by", "updated_at"])

        job_ids = list(
            invoice.lines.filter(job_id__isnull=False)
            .values_list("job_id", flat=True)
            .distinct()
        )
        if job_ids:
            mark_jobs_invoiced(job_ids, user=actor)

        from django.db import transaction
        from core.events import publish

        inv_id = invoice.id
        transaction.on_commit(lambda: publish("invoice_approved", invoice_id=inv_id))

    elif decision == "rejected":
        invoice.status = InvoiceStatus.DRAFT
        if user_uid:
            invoice.updated_by_id = user_uid
        invoice.save(update_fields=["status", "updated_by", "updated_at"])


def handle_adjustment_approval_decision(req_or_doc: Any, *args: Any, **kwargs: Any) -> None:
    """
    Approval decision callback for credit/debit notes.
    Accepts ApprovalRequest instance (req, actor) or (request_id, decision, notes, user).
    approved -> 'approved'.
    rejected -> 'draft'.
    """
    if isinstance(req_or_doc, ApprovalRequest):
        doc_id = req_or_doc.document_id
        decision = req_or_doc.status
        actor = args[0] if args else kwargs.get("actor") or kwargs.get("user")
    else:
        app_req = ApprovalRequest.objects.filter(id=req_or_doc).first()
        if app_req:
            doc_id = app_req.document_id
            decision = args[0] if args else kwargs.get("decision", kwargs.get("status", app_req.status))
            actor = args[2] if len(args) > 2 else kwargs.get("user") or kwargs.get("actor")
        else:
            doc_id = getattr(req_or_doc, "id", req_or_doc)
            decision = args[0] if args else kwargs.get("decision", kwargs.get("status", "approved"))
            actor = args[2] if len(args) > 2 else kwargs.get("user") or kwargs.get("actor")

    note = CreditDebitNote.objects.filter(id=doc_id).first()
    if not note:
        logger.warning("Adjustment approval handler references non-existent note %s", doc_id)
        return

    user_uid = getattr(actor, "id", None) if actor else None

    if decision == "approved":
        check_closed_financial_period(note.company_id, timezone.now().date())
        note.status = NoteStatus.APPROVED
        if user_uid:
            note.updated_by_id = user_uid
        note.save(update_fields=["status", "updated_by", "updated_at"])

        from django.db import transaction
        from core.events import publish

        n_id = note.id
        n_type = "credit_note" if note.note_type == "credit" else "debit_note"
        transaction.on_commit(lambda: publish("note_approved", note_id=n_id, note_type=n_type))

    elif decision == "rejected":
        note.status = NoteStatus.DRAFT
        if user_uid:
            note.updated_by_id = user_uid
        note.save(update_fields=["status", "updated_by", "updated_at"])
