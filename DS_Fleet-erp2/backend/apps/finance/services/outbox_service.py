import datetime
import logging
from typing import Any
import uuid
from django.db import transaction
from django.utils import timezone
from core.exceptions import BusinessRuleViolation
from apps.platform.models import Company, IntegrationEvent
from apps.finance.models import (
    FinancialPosting,
    FinancialPostingStatus,
)

logger = logging.getLogger(__name__)


def fetch_pending_postings(
    company: Company | uuid.UUID,
    limit: int = 100,
) -> list[dict[str, Any]]:
    """
    Selects pending postings with SKIP LOCKED, marks them as 'sent' with sent_at,
    and returns a structured payload with header + line-level Oracle references.
    """
    company_id = company.id if isinstance(company, Company) else company

    with transaction.atomic():
        postings = list(
            FinancialPosting.objects.select_for_update(skip_locked=True)
            .filter(company_id=company_id, status=FinancialPostingStatus.PENDING)
            .order_by("created_at")[:limit]
        )

        if not postings:
            return []

        now = timezone.now()
        posting_ids = [p.id for p in postings]

        FinancialPosting.objects.filter(id__in=posting_ids).update(
            status=FinancialPostingStatus.SENT,
            sent_at=now,
            updated_at=now,
        )

        # Refresh objects with related details for output building
        fresh_postings = (
            FinancialPosting.objects.filter(id__in=posting_ids)
            .select_related("currency")
            .prefetch_related(
                "lines__gl_account",
                "lines__cost_centre",
                "lines__vehicle",
                "lines__customer",
                "lines__vendor",
            )
            .order_by("created_at")
        )

        result: list[dict[str, Any]] = []
        for p in fresh_postings:
            lines_data = []
            for l in p.lines.all():
                lines_data.append({
                    "line_id": str(l.id),
                    "gl_account_code": l.gl_account.account_code,
                    "account_oracle_ref": l.gl_account.oracle_ref,
                    "cost_centre_code": l.cost_centre.code if l.cost_centre else None,
                    "cost_centre_oracle_ref": l.cost_centre.oracle_ref if l.cost_centre else None,
                    "vehicle_unit_no": l.vehicle.unit_no if l.vehicle else None,
                    "customer_code": l.customer.customer_code if l.customer else None,
                    "customer_oracle_ref": l.customer.oracle_customer_ref if l.customer else None,
                    "vendor_code": l.vendor.vendor_code if l.vendor else None,
                    "vendor_oracle_ref": l.vendor.oracle_vendor_ref if l.vendor else None,
                    "debit": str(l.debit),
                    "credit": str(l.credit),
                    "description": l.description,
                })

            result.append({
                "id": str(p.id),
                "company_id": str(p.company_id),
                "posting_no": p.posting_no,
                "source_type": p.source_type,
                "source_id": str(p.source_id),
                "posting_date": str(p.posting_date),
                "currency": p.currency.code,
                "total_debit": str(p.total_debit),
                "total_credit": str(p.total_credit),
                "sent_at": p.sent_at.isoformat() if p.sent_at else None,
                "lines": lines_data,
            })

        return result


def mark_posting_result(
    posting: FinancialPosting,
    accepted: bool,
    oracle_batch_ref: str | None = None,
    error: str | None = None,
) -> FinancialPosting:
    """
    Records the sync result from Oracle for a posting in 'sent' status.
    Transitions status to 'accepted' or 'failed', and logs an IntegrationEvent.
    """
    if posting.status != FinancialPostingStatus.SENT:
        raise BusinessRuleViolation(
            f"Only sent postings can be updated with results (current status: '{posting.status}')."
        )

    with transaction.atomic():
        if accepted:
            posting.status = FinancialPostingStatus.ACCEPTED
            posting.oracle_batch_ref = oracle_batch_ref
            posting.save(update_fields=["status", "oracle_batch_ref", "updated_at"])

            IntegrationEvent.objects.create(
                company=posting.company,
                integration="oracle",
                direction="out",
                event_type="posting",
                entity_type="financial_postings",
                entity_id=posting.id,
                status="success",
            )
        else:
            posting.status = FinancialPostingStatus.FAILED
            posting.error_message = error
            posting.save(update_fields=["status", "error_message", "updated_at"])

            IntegrationEvent.objects.create(
                company=posting.company,
                integration="oracle",
                direction="out",
                event_type="posting",
                entity_type="financial_postings",
                entity_id=posting.id,
                status="failed",
                error_message=error,
            )

    return posting


def reset_stuck_postings(
    company: Company | uuid.UUID | None = None,
    minutes: int = 60,
) -> int:
    """
    Resets postings stuck in 'sent' status longer than N minutes back to 'pending'.
    """
    cutoff = timezone.now() - datetime.timedelta(minutes=minutes)
    qs = FinancialPosting.objects.filter(
        status=FinancialPostingStatus.SENT,
        sent_at__lt=cutoff,
    )
    if company:
        company_id = company.id if isinstance(company, Company) else company
        qs = qs.filter(company_id=company_id)

    updated_count = qs.update(
        status=FinancialPostingStatus.PENDING,
        sent_at=None,
        updated_at=timezone.now(),
    )
    return updated_count
