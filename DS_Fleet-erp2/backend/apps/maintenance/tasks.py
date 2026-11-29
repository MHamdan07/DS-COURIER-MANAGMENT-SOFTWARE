from celery import shared_task
from apps.platform.models import Company
from apps.maintenance.services.schedule_service import (
    generate_maintenance_schedules,
    refresh_maintenance_schedules,
)


@shared_task
def refresh_maintenance_schedules_task():
    """
    Daily scheduled task to generate and refresh maintenance schedules
    across all active companies.
    """
    total_generated = 0
    total_refreshed = 0
    for company in Company.objects.all():
        total_generated += generate_maintenance_schedules(company.id)
        total_refreshed += refresh_maintenance_schedules(company.id)
    return {"generated": total_generated, "refreshed": total_refreshed}
