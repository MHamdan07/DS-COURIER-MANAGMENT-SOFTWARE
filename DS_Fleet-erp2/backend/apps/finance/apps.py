import logging
from django.apps import AppConfig

logger = logging.getLogger(__name__)


class FinanceConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.finance"
    verbose_name = "Finance Integration & GL"

    def ready(self):
        try:
            from core.events import subscribe
            from apps.finance.services.posting_service import (
                generate_posting,
                record_posting_failure,
            )

            def _safe_post(source_type, source_id, company_id=None):
                try:
                    generate_posting(source_type, source_id)
                except Exception as exc:
                    logger.exception("Failed generating posting for %s %s: %s", source_type, source_id, exc)
                    record_posting_failure(company_id, source_type, source_id, str(exc))

            # Billing events
            subscribe(
                "invoice_approved",
                lambda invoice_id, **kw: _safe_post("invoice", invoice_id, kw.get("company_id")),
            )
            subscribe(
                "note_approved",
                lambda note_id, note_type="credit_note", **kw: _safe_post(
                    "credit_note" if note_type in ("credit", "credit_note") else "debit_note",
                    note_id,
                    kw.get("company_id"),
                ),
            )

            # Costs events
            subscribe(
                "expense_approved",
                lambda expense_id, **kw: _safe_post("expense", expense_id, kw.get("company_id")),
            )
            subscribe(
                "fuel_approved",
                lambda fuel_id, **kw: _safe_post("fuel", fuel_id, kw.get("company_id")),
            )
            subscribe(
                "advance_issued",
                lambda advance_id, **kw: _safe_post("driver_advance", advance_id, kw.get("company_id")),
            )
            subscribe(
                "incentive_approved",
                lambda incentive_id, **kw: _safe_post("incentive", incentive_id, kw.get("company_id")),
            )

            # Maintenance events
            subscribe(
                "maintenance_completed",
                lambda job_id, **kw: _safe_post("maintenance_job", job_id, kw.get("company_id")),
            )
            subscribe(
                "stock_movement_posted",
                lambda movement_id, **kw: _safe_post("stock_movement", movement_id, kw.get("company_id")),
            )
            subscribe(
                "depreciation_entry_created",
                lambda entry_id, **kw: _safe_post("depreciation_entry", entry_id, kw.get("company_id")),
            )

        except Exception:
            logger.exception("Failed setting up finance event subscribers in ready()")
