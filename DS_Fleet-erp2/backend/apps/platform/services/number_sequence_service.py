import datetime
import uuid
from django.db import transaction
from django.db.models import Q
from django.utils import timezone
from core.exceptions import BusinessRuleViolation
from apps.platform.models import Company, NumberSequence


def get_next_number(
    company_id: uuid.UUID,
    branch_id: uuid.UUID | None,
    document_type: str,
    date: datetime.date | None = None,
) -> str:
    """
    Generates the next sequential document number according to company fiscal year
    and auto-provisions new fiscal-year rows when reset_policy == 'yearly'.
    Uses select_for_update() on NumberSequence to ensure serial safety.
    """
    if date is None:
        date = timezone.now().date()

    company = Company.objects.filter(id=company_id).first()
    if not company:
        raise BusinessRuleViolation(f"Company with id {company_id} not found.")

    fy_start = company.fiscal_year_start_month
    if date.month >= fy_start:
        fiscal_year = date.year
    else:
        fiscal_year = date.year - 1

    with transaction.atomic():
        # Check if sequence exists for this combination
        seq_qs = NumberSequence.objects.select_for_update().filter(
            company_id=company_id,
            branch_id=branch_id,
            document_type=document_type,
        )

        seq = seq_qs.filter(
            Q(reset_policy="yearly", fiscal_year=fiscal_year)
            | Q(reset_policy="never", fiscal_year__isnull=True)
        ).first()

        if not seq:
            # Look for recent sequence template for this document_type
            recent = (
                NumberSequence.objects.filter(
                    company_id=company_id,
                    branch_id=branch_id,
                    document_type=document_type,
                )
                .order_by("-created_at")
                .first()
            )

            if not recent:
                raise BusinessRuleViolation(
                    f"No number sequence configured for company {company_id}, "
                    f"branch {branch_id}, document_type '{document_type}'."
                )

            if recent.reset_policy == "yearly":
                seq, _ = NumberSequence.objects.get_or_create(
                    company_id=company_id,
                    branch_id=branch_id,
                    document_type=document_type,
                    fiscal_year=fiscal_year,
                    defaults={
                        "prefix": recent.prefix,
                        "next_number": 1,
                        "padding": recent.padding,
                        "reset_policy": "yearly",
                    },
                )
                # Re-select with select_for_update
                seq = NumberSequence.objects.select_for_update().get(id=seq.id)
            else:
                raise BusinessRuleViolation(
                    f"No number sequence configured for company {company_id}, "
                    f"branch {branch_id}, document_type '{document_type}'."
                )

        current_val = seq.next_number
        seq.next_number = current_val + 1
        seq.save(update_fields=["next_number", "updated_at"])

        formatted_num = str(current_val).zfill(seq.padding)
        return f"{seq.prefix}-{formatted_num}"
