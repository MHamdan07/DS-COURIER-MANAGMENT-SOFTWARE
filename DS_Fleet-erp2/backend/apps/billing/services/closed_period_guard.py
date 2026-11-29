import datetime
import uuid
from apps.platform.models import FinancialPeriod
from core.exceptions import BusinessRuleViolation


def check_closed_financial_period(company_id: uuid.UUID, target_date: datetime.date | datetime.datetime) -> None:
    """
    Refuses action if the company has a closed financial period covering target_date.
    """
    if isinstance(target_date, datetime.datetime):
        target_date = target_date.date()

    is_closed = FinancialPeriod.objects.filter(
        company_id=company_id,
        status="closed",
        start_date__lte=target_date,
        end_date__gte=target_date,
    ).exists()

    if is_closed:
        raise BusinessRuleViolation(
            f"Action refused: financial period covering date {target_date} is closed for company {company_id}."
        )
