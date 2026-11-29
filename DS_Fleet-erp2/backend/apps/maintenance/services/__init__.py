from .workshop_service import (
    add_workshop_capability,
    create_workshop,
    remove_workshop_capability,
)
from .job_service import (
    add_external_service,
    add_maintenance_labour,
    cancel_maintenance,
    complete_maintenance,
    recalc_maintenance_costs,
    request_maintenance,
    start_maintenance,
)
from .schedule_service import (
    generate_maintenance_schedules,
    refresh_maintenance_schedules,
)
from .inventory_service import (
    get_low_stock,
    issue_requisition,
    post_stock_movement,
    receive_purchase_request,
    submit_purchase_request,
    submit_requisition,
)
from .tyre_service import (
    correct_fitment_odometer,
    fit_tyre,
    get_tyre_cost_per_km,
    receive_retread,
    remove_tyre,
    scrap_tyre,
)
from .asset_service import (
    dispose_vehicle,
    record_vehicle_replacement,
    run_depreciation,
)
from .approval_handlers import (
    handle_maintenance_approval_decision,
    handle_purchase_approval_decision,
    handle_requisition_approval_decision,
)

__all__ = [
    "create_workshop",
    "add_workshop_capability",
    "remove_workshop_capability",
    "request_maintenance",
    "start_maintenance",
    "add_maintenance_labour",
    "add_external_service",
    "recalc_maintenance_costs",
    "complete_maintenance",
    "cancel_maintenance",
    "generate_maintenance_schedules",
    "refresh_maintenance_schedules",
    "post_stock_movement",
    "submit_requisition",
    "issue_requisition",
    "submit_purchase_request",
    "receive_purchase_request",
    "get_low_stock",
    "fit_tyre",
    "remove_tyre",
    "receive_retread",
    "scrap_tyre",
    "get_tyre_cost_per_km",
    "record_vehicle_replacement",
    "dispose_vehicle",
    "run_depreciation",
    "handle_maintenance_approval_decision",
    "handle_requisition_approval_decision",
    "handle_purchase_approval_decision",
]
