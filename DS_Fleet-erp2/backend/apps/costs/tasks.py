import os
from celery import shared_task
from apps.costs.integrations.tasks import poll_all_fuel_readings


@shared_task(name="apps.costs.tasks.poll_fuel_readings_task")
def poll_fuel_readings_task():
    """
    Scheduled task that polls fuel sensor readings in pull mode for configured companies.
    """
    if os.environ.get("FUEL_SENSOR_ENABLED", "").lower() not in ("true", "1", "yes", "t"):
        return {"skipped": "FUEL_SENSOR_ENABLED is false"}
    return poll_all_fuel_readings()
