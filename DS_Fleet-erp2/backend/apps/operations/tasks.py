from celery import shared_task
from apps.operations.services.exception_service import detect_delays


@shared_task
def detect_delays_task():
    """
    Scheduled task that inspects active dispatches and trips,
    detecting any that exceed their planned ETA + grace period.
    """
    return detect_delays()
