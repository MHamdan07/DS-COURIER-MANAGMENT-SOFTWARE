from django.apps import AppConfig


class OperationsConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.operations"
    verbose_name = "Operations"

    def ready(self):
        try:
            from apps.platform.services.approval_service import register_approval_handler
            from apps.operations.services.approval_handlers import (
                handle_dispatch_approval_decision,
                handle_job_approval_decision,
                handle_rrr_approval_decision,
            )

            register_approval_handler("rrr", handle_rrr_approval_decision)
            register_approval_handler("job", handle_job_approval_decision)
            register_approval_handler("dispatch", handle_dispatch_approval_decision)
        except ImportError:
            pass
