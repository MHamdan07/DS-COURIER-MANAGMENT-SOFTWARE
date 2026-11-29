import os
import uuid
from celery import shared_task
from apps.finance.services.outbox_service import reset_stuck_postings


@shared_task(name="apps.finance.tasks.reset_stuck_postings_task")
def reset_stuck_postings_task(company_id: str | None = None, minutes: int = 60) -> int:
    """
    Celery task to periodically reset stuck 'sent' postings back to 'pending'.
    """
    cid = uuid.UUID(company_id) if company_id else None
    return reset_stuck_postings(company=cid, minutes=minutes)


@shared_task(name="apps.finance.tasks.push_oracle_postings_task")
def push_oracle_postings_task():
    """
    Celery task to periodically push pending postings to Oracle for configured companies.
    """
    if os.environ.get("ORACLE_PUSH_ENABLED", "").lower() not in ("true", "1", "yes", "t"):
        return {"skipped": "ORACLE_PUSH_ENABLED is false"}
    from apps.finance.integrations.tasks import push_all_oracle_postings

    return push_all_oracle_postings()
