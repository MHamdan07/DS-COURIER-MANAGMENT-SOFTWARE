import logging
from django.apps import AppConfig

logger = logging.getLogger(__name__)


class AnalyticsConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.analytics"
    verbose_name = "P&L, KPIs & Analytics"

    def ready(self):
        try:
            from core.events import subscribe
            from apps.analytics.tasks import trigger_vehicle_pnl_refresh

            def _on_fuel_approved(fuel_id=None, **kw):
                if not fuel_id:
                    return
                from apps.costs.models.fuel import FuelTransaction
                fuel = FuelTransaction.objects.filter(id=fuel_id).first()
                if fuel and fuel.vehicle_id:
                    trigger_vehicle_pnl_refresh(fuel.company_id, fuel.vehicle_id, fuel.transacted_at.date())

            def _on_fuel_deleted(company_id=None, vehicle_id=None, target_date=None, **kw):
                if company_id and vehicle_id and target_date:
                    trigger_vehicle_pnl_refresh(company_id, vehicle_id, target_date)

            def _on_expense_approved(expense_id=None, **kw):
                if not expense_id:
                    return
                from apps.costs.models.expenses import Expense
                expense = Expense.objects.filter(id=expense_id).first()
                if expense and expense.vehicle_id:
                    trigger_vehicle_pnl_refresh(expense.company_id, expense.vehicle_id, expense.expense_date)

            def _on_maintenance_completed(job_id=None, **kw):
                if not job_id:
                    return
                from apps.maintenance.models.job import MaintenanceJob
                job = MaintenanceJob.objects.filter(id=job_id).first()
                if job and job.vehicle_id:
                    j_date = job.end_at.date() if job.end_at else job.created_at.date()
                    trigger_vehicle_pnl_refresh(job.company_id, job.vehicle_id, j_date)

            def _on_invoice_updated(invoice_id=None, **kw):
                if not invoice_id:
                    return
                from apps.billing.models.invoice import Invoice
                inv = Invoice.objects.filter(id=invoice_id).prefetch_related("lines__trip").first()
                if inv:
                    veh_ids = {line.trip.vehicle_id for line in inv.lines.all() if line.trip and line.trip.vehicle_id}
                    inv_date = inv.issue_date or inv.created_at.date()
                    for vid in veh_ids:
                        trigger_vehicle_pnl_refresh(inv.company_id, vid, inv_date)

            subscribe("fuel_approved", _on_fuel_approved)
            subscribe("fuel_deleted", _on_fuel_deleted)
            subscribe("expense_approved", _on_expense_approved)
            subscribe("maintenance_completed", _on_maintenance_completed)
            subscribe("invoice_approved", _on_invoice_updated)
            subscribe("invoice_posted", _on_invoice_updated)

        except Exception as exc:
            logger.debug("Failed registering analytics event subscribers: %s", exc)
