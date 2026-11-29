from django.apps import AppConfig


class BillingConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.billing"
    verbose_name = "Billing & Invoicing"

    def ready(self):
        try:
            from apps.platform.services.approval_service import register_approval_handler
            from apps.billing.services.approval_handlers import (
                handle_invoice_approval_decision,
                handle_adjustment_approval_decision,
            )

            register_approval_handler("invoice", handle_invoice_approval_decision)
            register_approval_handler("adjustment", handle_adjustment_approval_decision)
        except ImportError:
            pass

        try:
            from apps.operations.services.trip_service import register_trip_financial_close_guard
            from apps.billing.services.trip_close_guard import check_trip_job_invoiced_before_financial_close

            register_trip_financial_close_guard(check_trip_job_invoiced_before_financial_close)
        except ImportError:
            pass
