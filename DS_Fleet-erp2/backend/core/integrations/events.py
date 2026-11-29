import logging
import uuid
from typing import Any
from django.utils import timezone
from apps.platform.models import Company, IntegrationEvent

logger = logging.getLogger(__name__)


def record_integration_event(
    company: Company | uuid.UUID | str | None,
    integration: str,  # tracker, oracle, fuel
    direction: str,    # in, out
    event_type: str,
    status: str,       # success, failed
    entity_type: str | None = None,
    entity_id: uuid.UUID | None = None,
    error_message: str | None = None,
) -> IntegrationEvent | None:
    """
    Records an integration audit event in the integration_events table.
    Catches and logs any database exceptions to ensure audit recording never
    disrupts primary processing.
    """
    company_obj = None
    if isinstance(company, Company):
        company_obj = company
    elif isinstance(company, uuid.UUID):
        company_obj = Company.objects.filter(id=company).first()
    elif isinstance(company, str):
        try:
            cid = uuid.UUID(company)
            company_obj = Company.objects.filter(id=cid).first()
        except ValueError:
            company_obj = Company.objects.filter(code=company).first()

    try:
        return IntegrationEvent.objects.create(
            company=company_obj,
            integration=integration,
            direction=direction,
            event_type=event_type,
            entity_type=entity_type,
            entity_id=entity_id,
            status=status,
            error_message=error_message,
            occurred_at=timezone.now(),
        )
    except Exception as exc:
        logger.exception(
            "Failed to record IntegrationEvent for %s %s (%s): %s",
            integration,
            direction,
            event_type,
            exc,
        )
        return None
