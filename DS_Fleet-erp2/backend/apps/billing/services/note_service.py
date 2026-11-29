from decimal import Decimal
from typing import Any
import uuid
from django.db import transaction
from django.db.models import Sum
from django.utils import timezone
from apps.billing.models import (
    CreditDebitNote,
    Invoice,
    InvoiceStatus,
    NoteStatus,
    NoteType,
)
from apps.billing.services.closed_period_guard import check_closed_financial_period
from apps.platform.models import ApprovalRequest
from apps.platform.services.approval_service import (
    handle_missing_approval_rule,
    has_applicable_rule,
    submit_for_approval,
)
from apps.platform.services.number_sequence_service import get_next_number
from core.exceptions import BusinessRuleViolation


def get_invoice_balance(invoice_id: uuid.UUID) -> Decimal:
    """
    Returns current net balance for an approved or posted invoice:
    invoice.total_amount + approved/posted debits - approved/posted credits.
    """
    invoice = Invoice.objects.filter(id=invoice_id).first()
    if not invoice:
        raise BusinessRuleViolation(f"Invoice {invoice_id} not found.")

    debits = (
        CreditDebitNote.objects.filter(
            invoice_id=invoice.id,
            note_type=NoteType.DEBIT,
            status__in=[NoteStatus.APPROVED, NoteStatus.POSTED],
        ).aggregate(s=Sum("total_amount"))["s"]
        or Decimal("0.00")
    )

    credits = (
        CreditDebitNote.objects.filter(
            invoice_id=invoice.id,
            note_type=NoteType.CREDIT,
            status__in=[NoteStatus.APPROVED, NoteStatus.POSTED],
        ).aggregate(s=Sum("total_amount"))["s"]
        or Decimal("0.00")
    )

    return round(invoice.total_amount + debits - credits, 2)


def get_available_credit_limit(
    invoice: Invoice,
    excluding_note_id: uuid.UUID | None = None,
) -> Decimal:
    """
    Calculates the maximum credit amount permitted for an invoice:
    invoice total + approved/posted debits - approved/posted/pending credits.
    """
    debits = (
        CreditDebitNote.objects.filter(
            invoice_id=invoice.id,
            note_type=NoteType.DEBIT,
            status__in=[NoteStatus.APPROVED, NoteStatus.POSTED],
        ).aggregate(s=Sum("total_amount"))["s"]
        or Decimal("0.00")
    )

    credits_qs = CreditDebitNote.objects.filter(
        invoice_id=invoice.id,
        note_type=NoteType.CREDIT,
        status__in=[NoteStatus.APPROVED, NoteStatus.POSTED, NoteStatus.PENDING_APPROVAL],
    )
    if excluding_note_id:
        credits_qs = credits_qs.exclude(id=excluding_note_id)

    credits = credits_qs.aggregate(s=Sum("total_amount"))["s"] or Decimal("0.00")
    return round(invoice.total_amount + debits - credits, 2)


def create_note(
    invoice_id: uuid.UUID,
    note_type: str,
    amount: Decimal,
    reason: str,
    tax_amount: Decimal | None = None,
    user: Any = None,
) -> CreditDebitNote:
    """
    Creates a draft credit or debit note for an approved or posted invoice.
    Rule 9:
    - invoice must be approved or posted;
    - tax defaults to the invoice's effective tax rate;
    - credit total may not exceed invoice total + approved/posted debits - approved/posted/pending credits;
    - numbering 'credit_note' / 'debit_note' on the invoice's branch.
    """
    if note_type not in NoteType.values:
        raise BusinessRuleViolation(f"Invalid note type: '{note_type}'. Expected 'credit' or 'debit'.")

    invoice = Invoice.objects.select_related("customer", "company", "branch").filter(id=invoice_id).first()
    if not invoice:
        raise BusinessRuleViolation(f"Invoice {invoice_id} not found.")

    if invoice.status not in [InvoiceStatus.APPROVED, InvoiceStatus.POSTED]:
        raise BusinessRuleViolation(
            f"Cannot create notes for invoice {invoice.invoice_no}: status is '{invoice.status}' "
            "(must be 'approved' or 'posted')."
        )

    if amount <= Decimal("0.00"):
        raise BusinessRuleViolation("Note amount must be greater than zero.")

    check_closed_financial_period(invoice.company_id, timezone.now().date())

    # Effective tax rate calculation
    net_taxable = invoice.subtotal - invoice.discount_amount
    if net_taxable > Decimal("0.00"):
        effective_tax_rate = invoice.tax_amount / net_taxable
    else:
        effective_tax_rate = Decimal("0.00")

    if tax_amount is None:
        calc_tax_amount = round(amount * effective_tax_rate, 2)
    else:
        calc_tax_amount = round(tax_amount, 2)

    total_amount = amount + calc_tax_amount

    # Credit limit validation
    if note_type == NoteType.CREDIT:
        avail_limit = get_available_credit_limit(invoice)
        if total_amount > avail_limit:
            raise BusinessRuleViolation(
                f"Credit note total ({total_amount}) exceeds the maximum allowable credit limit ({avail_limit}) "
                f"for invoice {invoice.invoice_no}."
            )

    doc_type = "credit_note" if note_type == NoteType.CREDIT else "debit_note"
    note_no = get_next_number(
        company_id=invoice.company_id,
        branch_id=invoice.branch_id,
        document_type=doc_type,
        date=timezone.now().date(),
    )

    user_uid = getattr(user, "id", None) if user else None

    note = CreditDebitNote.objects.create(
        company_id=invoice.company_id,
        note_no=note_no,
        note_type=note_type,
        invoice=invoice,
        customer_id=invoice.customer_id,
        reason=reason,
        amount=amount,
        tax_amount=calc_tax_amount,
        status=NoteStatus.DRAFT,
        created_by_id=user_uid,
        updated_by_id=user_uid,
    )
    note.refresh_from_db()
    return note


def submit_note(note_id: uuid.UUID, user: Any = None) -> CreditDebitNote:
    """
    Submits a credit or debit note for approval or auto-approves if no rule applies.
    """
    note = CreditDebitNote.objects.select_related("invoice", "invoice__branch").filter(id=note_id).first()
    if not note:
        raise BusinessRuleViolation(f"Note {note_id} not found.")

    if note.status != NoteStatus.DRAFT:
        raise BusinessRuleViolation(
            f"Cannot submit note {note.note_no}: status is '{note.status}' (expected 'draft')."
        )

    check_closed_financial_period(note.company_id, timezone.now().date())

    # Re-verify credit limit at submission excluding itself
    if note.note_type == NoteType.CREDIT:
        avail_limit = get_available_credit_limit(note.invoice, excluding_note_id=note.id)
        if note.total_amount > avail_limit:
            raise BusinessRuleViolation(
                f"Credit note total ({note.total_amount}) exceeds the maximum allowable credit limit ({avail_limit}) "
                f"for invoice {note.invoice.invoice_no}."
            )

    user_uid = getattr(user, "id", None) if user else None
    total_amount = note.total_amount

    rule_exists = has_applicable_rule(
        company_id=note.company_id,
        document_type="adjustment",
        amount=total_amount,
    )

    if rule_exists:
        submit_for_approval(
            company_id=note.company_id,
            branch_id=note.invoice.branch_id,
            document_type="adjustment",
            document_id=note.id,
            amount=total_amount,
            requested_by=user,
        )
        note.status = NoteStatus.PENDING_APPROVAL
    else:
        handle_missing_approval_rule(
            company_id=note.company_id,
            branch_id=note.invoice.branch_id,
            document_type="adjustment",
            document_id=note.id,
            amount=total_amount,
            requested_by=user,
        )
        note.status = NoteStatus.APPROVED
        from core.events import publish

        n_id = note.id
        n_type = "credit_note" if note.note_type == "credit" else "debit_note"
        transaction.on_commit(lambda: publish("note_approved", note_id=n_id, note_type=n_type))

    if user_uid:
        note.updated_by_id = user_uid
    note.save(update_fields=["status", "updated_by", "updated_at"])
    note.refresh_from_db()
    return note


def cancel_note(note_id: uuid.UUID, user: Any = None) -> CreditDebitNote:
    """
    Cancels a note in draft or pending_approval status.
    """
    note = CreditDebitNote.objects.filter(id=note_id).first()
    if not note:
        raise BusinessRuleViolation(f"Note {note_id} not found.")

    if note.status not in [NoteStatus.DRAFT, NoteStatus.PENDING_APPROVAL]:
        raise BusinessRuleViolation(
            f"Cannot cancel note {note.note_no}: status is '{note.status}' "
            "(only draft or pending_approval can be cancelled)."
        )

    if note.status == NoteStatus.PENDING_APPROVAL:
        pending_req = ApprovalRequest.objects.filter(
            company_id=note.company_id,
            document_type="adjustment",
            document_id=note.id,
            status="pending",
        ).first()
        if pending_req:
            pending_req.status = "rejected"
            pending_req.decision_notes = "Cancelled by user"
            pending_req.decided_at = timezone.now()
            pending_req.save(update_fields=["status", "decision_notes", "decided_at", "updated_at"])

    user_uid = getattr(user, "id", None) if user else None
    note.status = NoteStatus.CANCELLED
    if user_uid:
        note.updated_by_id = user_uid
    note.save(update_fields=["status", "updated_by", "updated_at"])
    note.refresh_from_db()
    return note


def mark_note_posted(note_id: uuid.UUID, user: Any = None) -> CreditDebitNote:
    """Internal hook for Finance module (Stage 8) when accounting posting is created."""
    note = CreditDebitNote.objects.filter(id=note_id).first()
    if not note:
        raise BusinessRuleViolation(f"Note {note_id} not found.")
    if note.status != NoteStatus.APPROVED:
        raise BusinessRuleViolation(f"Only approved notes can be marked posted (current: '{note.status}').")
    note.status = NoteStatus.POSTED
    user_uid = getattr(user, "id", None) if user else None
    if user_uid:
        note.updated_by_id = user_uid
    note.save(update_fields=["status", "updated_by", "updated_at"])
    note.refresh_from_db()
    return note
