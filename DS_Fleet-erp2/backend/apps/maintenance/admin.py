from django.contrib import admin
from .models import (
    DepreciationEntry,
    MaintenanceExternalService,
    MaintenanceJob,
    MaintenanceLabour,
    MaintenancePlan,
    MaintenanceSchedule,
    Part,
    PartCategory,
    PurchaseRequest,
    PurchaseRequestLine,
    Requisition,
    RequisitionLine,
    ServiceCategory,
    StockBalance,
    StockLocation,
    StockMovement,
    Tyre,
    TyreFitment,
    TyreRetread,
    VehicleAssetBook,
    Workshop,
    WorkshopCapability,
)


@admin.register(ServiceCategory)
class ServiceCategoryAdmin(admin.ModelAdmin):
    list_display = ("code", "name")
    search_fields = ("code", "name")


@admin.register(Workshop)
class WorkshopAdmin(admin.ModelAdmin):
    list_display = ("code", "name", "workshop_type", "status", "company")
    list_filter = ("workshop_type", "status", "company")
    search_fields = ("code", "name")


@admin.register(WorkshopCapability)
class WorkshopCapabilityAdmin(admin.ModelAdmin):
    list_display = ("workshop", "service_category")


@admin.register(MaintenancePlan)
class MaintenancePlanAdmin(admin.ModelAdmin):
    list_display = ("name", "service_category", "interval_km", "interval_days", "status")
    list_filter = ("status", "company")
    search_fields = ("name",)


@admin.register(MaintenanceSchedule)
class MaintenanceScheduleAdmin(admin.ModelAdmin):
    list_display = ("maintenance_plan", "vehicle", "next_due_date", "next_due_km", "status")
    list_filter = ("status",)
    search_fields = ("vehicle__unit_no", "maintenance_plan__name")


@admin.register(MaintenanceJob)
class MaintenanceJobAdmin(admin.ModelAdmin):
    list_display = ("job_card_no", "vehicle", "workshop", "maintenance_type", "status", "total_cost")
    list_filter = ("maintenance_type", "status", "company")
    search_fields = ("job_card_no", "vehicle__unit_no")


@admin.register(PartCategory)
class PartCategoryAdmin(admin.ModelAdmin):
    list_display = ("code", "name", "category_group")
    list_filter = ("category_group",)
    search_fields = ("code", "name")


@admin.register(Part)
class PartAdmin(admin.ModelAdmin):
    list_display = ("part_no", "name", "part_category", "unit_of_measure", "min_stock_level", "status")
    list_filter = ("status", "company", "part_category")
    search_fields = ("part_no", "name")


@admin.register(StockLocation)
class StockLocationAdmin(admin.ModelAdmin):
    list_display = ("name", "branch", "workshop", "status", "company")
    list_filter = ("status", "company")
    search_fields = ("name",)


@admin.register(StockBalance)
class StockBalanceAdmin(admin.ModelAdmin):
    list_display = ("part", "stock_location", "quantity_on_hand", "average_unit_cost", "stock_value")
    search_fields = ("part__part_no", "stock_location__name")


@admin.register(Requisition)
class RequisitionAdmin(admin.ModelAdmin):
    list_display = ("requisition_no", "branch", "status", "created_at")
    list_filter = ("status", "company")
    search_fields = ("requisition_no",)


@admin.register(PurchaseRequest)
class PurchaseRequestAdmin(admin.ModelAdmin):
    list_display = ("pr_no", "vendor", "total_amount", "status", "created_at")
    list_filter = ("status", "company")
    search_fields = ("pr_no",)


@admin.register(StockMovement)
class StockMovementAdmin(admin.ModelAdmin):
    list_display = ("movement_no", "part", "stock_location", "movement_type", "quantity", "unit_cost", "total_cost")
    list_filter = ("movement_type", "company")
    search_fields = ("movement_no", "part__part_no")


@admin.register(Tyre)
class TyreAdmin(admin.ModelAdmin):
    list_display = ("serial_no", "brand", "size", "status", "current_vehicle", "current_position")
    list_filter = ("status", "company", "brand")
    search_fields = ("serial_no", "brand")


@admin.register(TyreFitment)
class TyreFitmentAdmin(admin.ModelAdmin):
    list_display = ("tyre", "vehicle", "position", "installed_at", "removed_at")
    search_fields = ("tyre__serial_no", "vehicle__unit_no")


@admin.register(TyreRetread)
class TyreRetreadAdmin(admin.ModelAdmin):
    list_display = ("tyre", "vendor", "sent_at", "returned_at", "status", "cost")
    list_filter = ("status",)
    search_fields = ("tyre__serial_no",)


@admin.register(VehicleAssetBook)
class VehicleAssetBookAdmin(admin.ModelAdmin):
    list_display = ("vehicle", "acquisition_date", "acquisition_cost", "status")
    list_filter = ("status",)
    search_fields = ("vehicle__unit_no",)


@admin.register(DepreciationEntry)
class DepreciationEntryAdmin(admin.ModelAdmin):
    list_display = ("asset_type", "financial_period", "amount", "accumulated_amount", "book_value")
    list_filter = ("asset_type",)
