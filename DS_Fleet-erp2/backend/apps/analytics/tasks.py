import logging
from celery import shared_task
from django.utils import timezone

from apps.platform.models import Company, FinancialPeriod
from apps.analytics.services import refresh_analytics

logger = logging.getLogger(__name__)


@shared_task(name="apps.analytics.tasks.nightly_analytics_refresh")
def nightly_analytics_refresh():
    """
    Nightly Celery refresh:
    Refreshes metrics for:
    1. The period containing today (always).
    2. The previous period only if it is still open.
    """
    today = timezone.now().date()
    companies = Company.objects.all()
    total_refreshed = 0

    for company in companies:
        current_period = FinancialPeriod.objects.filter(
            company=company,
            start_date__lte=today,
            end_date__gte=today,
        ).first()

        if current_period:
            try:
                refresh_analytics(company, current_period)
                total_refreshed += 1
            except Exception as exc:
                logger.exception(
                    "Failed refreshing current analytics for company %s period %s: %s",
                    company.id,
                    current_period.id,
                    exc,
                )

            # Previous period: end_date < current_period.start_date
            prev_period = (
                FinancialPeriod.objects.filter(
                    company=company,
                    end_date__lt=current_period.start_date,
                )
                .order_by("-end_date")
                .first()
            )

            if prev_period and prev_period.status == "open":
                try:
                    refresh_analytics(company, prev_period)
                    total_refreshed += 1
                except Exception as exc:
                    logger.exception(
                        "Failed refreshing previous analytics for company %s period %s: %s",
                        company.id,
                        prev_period.id,
                        exc,
                    )

    return {"total_periods_refreshed": total_refreshed}


@shared_task(name="apps.analytics.tasks.refresh_vehicle_pnl_for_date_task")
def refresh_vehicle_pnl_for_date_task(company_id: str, vehicle_id: str, target_date_str: str):
    from datetime import date
    from apps.platform.models import FinancialPeriod
    from apps.analytics.services.refresh_service import refresh_vehicle_period_metrics

    try:
        target_date = date.fromisoformat(target_date_str) if isinstance(target_date_str, str) else target_date_str
        period = FinancialPeriod.objects.filter(
            company_id=company_id,
            start_date__lte=target_date,
            end_date__gte=target_date,
        ).first()
        if period:
            refresh_vehicle_period_metrics(company=company_id, period=period, vehicle=vehicle_id)
            logger.info("Successfully refreshed vehicle P&L for vehicle %s, period %s", vehicle_id, period.id)
    except Exception as exc:
        logger.exception("Failed refreshing vehicle P&L for vehicle %s on date %s: %s", vehicle_id, target_date_str, exc)


def trigger_vehicle_pnl_refresh(company_id, vehicle_id, target_date):
    """
    Schedules vehicle P&L metrics refresh via Celery on transaction commit.
    Works eagerly when Redis is absent.
    """
    if not company_id or not vehicle_id or not target_date:
        return
    from django.db import transaction
    date_str = target_date.isoformat() if hasattr(target_date, "isoformat") else str(target_date)
    cid_str = str(company_id)
    vid_str = str(vehicle_id)
    connection = transaction.get_connection()
    if connection.in_atomic_block:
        transaction.on_commit(lambda: refresh_vehicle_pnl_for_date_task.delay(cid_str, vid_str, date_str))
    else:
        refresh_vehicle_pnl_for_date_task.delay(cid_str, vid_str, date_str)
