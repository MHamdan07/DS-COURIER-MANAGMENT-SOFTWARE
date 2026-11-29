from .workshop import (
    ServiceCategory,
    Workshop,
    WorkshopCapability,
    WorkshopStatus,
    WorkshopType,
)
from .plan import (
    MaintenancePlan,
    MaintenanceSchedule,
    PlanStatus,
    ScheduleStatus,
)
from .job import (
    MaintenanceExternalService,
    MaintenanceJob,
    MaintenanceJobStatus,
    MaintenanceLabour,
    MaintenanceType,
)
from .inventory import (
    Part,
    PartCategory,
    PartCategoryGroup,
    PartStatus,
    PurchaseRequest,
    PurchaseRequestLine,
    PurchaseRequestStatus,
    Requisition,
    RequisitionLine,
    RequisitionStatus,
    StockBalance,
    StockLocation,
    StockLocationStatus,
    StockMovement,
    StockMovementType,
)
from .tyre import (
    Tyre,
    TyreFitment,
    TyreRetread,
    TyreRetreadStatus,
    TyreStatus,
)
from .asset import (
    AssetType,
    DepreciationEntry,
    DepreciationMethod,
    VehicleAssetBook,
    VehicleAssetStatus,
)

__all__ = [
    # Workshop
    "ServiceCategory",
    "Workshop",
    "WorkshopType",
    "WorkshopStatus",
    "WorkshopCapability",
    # Plans & Schedules
    "MaintenancePlan",
    "PlanStatus",
    "MaintenanceSchedule",
    "ScheduleStatus",
    # Jobs
    "MaintenanceJob",
    "MaintenanceType",
    "MaintenanceJobStatus",
    "MaintenanceLabour",
    "MaintenanceExternalService",
    # Inventory
    "PartCategory",
    "PartCategoryGroup",
    "Part",
    "PartStatus",
    "StockLocation",
    "StockLocationStatus",
    "StockBalance",
    "Requisition",
    "RequisitionStatus",
    "RequisitionLine",
    "PurchaseRequest",
    "PurchaseRequestStatus",
    "PurchaseRequestLine",
    "StockMovement",
    "StockMovementType",
    # Tyres
    "Tyre",
    "TyreStatus",
    "TyreFitment",
    "TyreRetread",
    "TyreRetreadStatus",
    # Assets
    "VehicleAssetBook",
    "DepreciationMethod",
    "VehicleAssetStatus",
    "DepreciationEntry",
    "AssetType",
]
