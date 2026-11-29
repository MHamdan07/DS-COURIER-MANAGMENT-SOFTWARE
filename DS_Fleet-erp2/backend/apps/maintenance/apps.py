from django.apps import AppConfig


class MaintenanceConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.maintenance"
    verbose_name = "Maintenance"

    def ready(self):
        try:
            from apps.platform.services.approval_service import register_approval_handler
            from apps.maintenance.services.approval_handlers import (
                handle_maintenance_approval_decision,
                handle_purchase_approval_decision,
                handle_requisition_approval_decision,
            )

            register_approval_handler("maintenance", handle_maintenance_approval_decision)
            register_approval_handler("requisition", handle_requisition_approval_decision)
            register_approval_handler("purchase", handle_purchase_approval_decision)
        except ImportError:
            pass
