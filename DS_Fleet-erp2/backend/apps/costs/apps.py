from django.apps import AppConfig


class CostsConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.costs"
    verbose_name = "Costs & Expenses"

    def ready(self):
        try:
            from apps.platform.services.approval_service import register_approval_handler
            from apps.costs.services.approval_handlers import (
                handle_fuel_approval_decision,
                handle_expense_approval_decision,
                handle_incentive_approval_decision,
            )

            register_approval_handler("fuel", handle_fuel_approval_decision)
            register_approval_handler("expense", handle_expense_approval_decision)
            register_approval_handler("incentive", handle_incentive_approval_decision)
        except ImportError:
            pass

        try:
            from apps.operations.services.trip_service import register_trip_financial_close_guard
            from apps.costs.services.trip_close_guard import check_trip_costs_before_close

            register_trip_financial_close_guard(check_trip_costs_before_close)
        except ImportError:
            pass
