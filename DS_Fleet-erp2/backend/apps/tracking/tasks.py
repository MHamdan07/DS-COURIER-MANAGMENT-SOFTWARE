import os
from celery import shared_task
from apps.tracking.services.checks_service import run_tracking_checks


@shared_task(name="apps.tracking.tasks.run_tracking_checks_task")
def run_tracking_checks_task(company_id=None):
    """
    Scheduled task that executes all 7 tracking rules.
    """
    if os.environ.get("TRACKING_ENABLED", "").lower() not in ("true", "1", "yes", "t"):
        return {"skipped": "TRACKING_ENABLED is false"}
    return run_tracking_checks(company_id=company_id)


@shared_task(name="apps.tracking.tasks.poll_tracker_telemetry_task")
def poll_tracker_telemetry_task():
    """
    Scheduled task that polls GPS tracker telemetry in pull mode for configured companies.
    """
    if os.environ.get("TRACKING_ENABLED", "").lower() not in ("true", "1", "yes", "t"):
        return {"skipped": "TRACKING_ENABLED is false"}
    from apps.tracking.integrations.tasks import poll_all_tracker_telemetry

    return poll_all_tracker_telemetry()
