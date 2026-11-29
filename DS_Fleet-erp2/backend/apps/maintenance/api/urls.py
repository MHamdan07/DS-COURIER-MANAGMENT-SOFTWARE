from django.urls import include, path
from rest_framework.routers import DefaultRouter
from .views import (
    DepreciationEntryViewSet,
    MaintenanceJobViewSet,
    MaintenancePlanViewSet,
    MaintenanceScheduleViewSet,
    PartCategoryViewSet,
    PartViewSet,
    PurchaseRequestLineViewSet,
    PurchaseRequestViewSet,
    RequisitionLineViewSet,
    RequisitionViewSet,
    ServiceCategoryViewSet,
    StockBalanceViewSet,
    StockLocationViewSet,
    StockMovementViewSet,
    TyreFitmentViewSet,
    TyreRetreadViewSet,
    TyreViewSet,
    VehicleAssetBookViewSet,
    WorkshopCapabilityViewSet,
    WorkshopViewSet,
)

router = DefaultRouter()
router.register(r"service-categories", ServiceCategoryViewSet, basename="service-category")
router.register(r"workshops", WorkshopViewSet, basename="workshop")
router.register(r"workshop-capabilities", WorkshopCapabilityViewSet, basename="workshop-capability")
router.register(r"plans", MaintenancePlanViewSet, basename="maintenance-plan")
router.register(r"schedules", MaintenanceScheduleViewSet, basename="maintenance-schedule")
router.register(r"jobs", MaintenanceJobViewSet, basename="maintenance-job")
router.register(r"part-categories", PartCategoryViewSet, basename="part-category")
router.register(r"parts", PartViewSet, basename="part")
router.register(r"stock-locations", StockLocationViewSet, basename="stock-location")
router.register(r"stock-balances", StockBalanceViewSet, basename="stock-balance")
router.register(r"requisitions", RequisitionViewSet, basename="requisition")
router.register(r"requisition-lines", RequisitionLineViewSet, basename="requisition-line")
router.register(r"purchase-requests", PurchaseRequestViewSet, basename="purchase-request")
router.register(r"purchase-request-lines", PurchaseRequestLineViewSet, basename="purchase-request-line")
router.register(r"stock-movements", StockMovementViewSet, basename="stock-movement")
router.register(r"tyres", TyreViewSet, basename="tyre")
router.register(r"tyre-fitments", TyreFitmentViewSet, basename="tyre-fitment")
router.register(r"tyre-retreads", TyreRetreadViewSet, basename="tyre-retread")
router.register(r"asset-books", VehicleAssetBookViewSet, basename="vehicle-asset-book")
router.register(r"depreciation-entries", DepreciationEntryViewSet, basename="depreciation-entry")

urlpatterns = [
    path("", include(router.urls)),
]
