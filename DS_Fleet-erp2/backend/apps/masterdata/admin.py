from django.contrib import admin
from apps.masterdata.models import (
    City,
    Contract,
    Customer,
    CustomerContact,
    Document,
    DocumentType,
    Driver,
    DriverAssignment,
    DriverLicense,
    Incident,
    Location,
    RateCard,
    RateCardLine,
    Route,
    TrackerDevice,
    Vehicle,
    VehicleAttachment,
    VehicleType,
    Vendor,
)


@admin.register(VehicleType)
class VehicleTypeAdmin(admin.ModelAdmin):
    list_display = ["code", "name", "category", "created_at"]
    search_fields = ["code", "name"]
    list_filter = ["category"]


@admin.register(City)
class CityAdmin(admin.ModelAdmin):
    list_display = ["name", "province", "country"]
    search_fields = ["name", "province", "country"]
    list_filter = ["province", "country"]


@admin.register(Vendor)
class VendorAdmin(admin.ModelAdmin):
    list_display = ["vendor_code", "name", "company", "vendor_type", "status"]
    search_fields = ["vendor_code", "name", "oracle_vendor_ref"]
    list_filter = ["vendor_type", "status", "company"]


@admin.register(DocumentType)
class DocumentTypeAdmin(admin.ModelAdmin):
    list_display = ["code", "name", "applies_to", "requires_expiry", "alert_days_before"]
    search_fields = ["code", "name"]
    list_filter = ["applies_to", "requires_expiry"]


@admin.register(Document)
class DocumentAdmin(admin.ModelAdmin):
    list_display = ["document_type", "entity_type", "entity_id", "document_no", "expiry_date", "status", "company"]
    search_fields = ["document_no", "file_name"]
    list_filter = ["status", "document_type", "company"]


@admin.register(TrackerDevice)
class TrackerDeviceAdmin(admin.ModelAdmin):
    list_display = ["device_id", "company", "provider", "status"]
    search_fields = ["device_id", "provider"]
    list_filter = ["status", "company"]


@admin.register(Vehicle)
class VehicleAdmin(admin.ModelAdmin):
    list_display = ["unit_no", "registration_no", "company", "home_branch", "vehicle_type", "current_status", "current_odometer_km"]
    search_fields = ["unit_no", "registration_no", "manufacturer", "model"]
    list_filter = ["current_status", "ownership_status", "fuel_type", "company"]


@admin.register(VehicleAttachment)
class VehicleAttachmentAdmin(admin.ModelAdmin):
    list_display = ["prime_mover", "trailer", "attached_at", "detached_at", "change_type"]
    list_filter = ["change_type"]


@admin.register(Driver)
class DriverAdmin(admin.ModelAdmin):
    list_display = ["employee_code", "full_name", "company", "home_branch", "status"]
    search_fields = ["employee_code", "full_name", "phone"]
    list_filter = ["status", "company"]


@admin.register(DriverLicense)
class DriverLicenseAdmin(admin.ModelAdmin):
    list_display = ["driver", "license_no", "license_class", "expiry_date", "is_current"]
    search_fields = ["license_no", "driver__full_name"]
    list_filter = ["is_current", "license_class"]


@admin.register(DriverAssignment)
class DriverAssignmentAdmin(admin.ModelAdmin):
    list_display = ["driver", "vehicle", "assigned_from", "assigned_to"]
    search_fields = ["driver__full_name", "vehicle__unit_no"]


@admin.register(Customer)
class CustomerAdmin(admin.ModelAdmin):
    list_display = ["customer_code", "name", "company", "owner_branch", "billing_cycle", "status"]
    search_fields = ["customer_code", "name", "tax_registration_no", "oracle_customer_ref"]
    list_filter = ["status", "billing_cycle", "company"]


@admin.register(CustomerContact)
class CustomerContactAdmin(admin.ModelAdmin):
    list_display = ["customer", "name", "contact_role", "phone", "email"]
    search_fields = ["name", "email", "phone"]
    list_filter = ["contact_role"]


@admin.register(Location)
class LocationAdmin(admin.ModelAdmin):
    list_display = ["name", "company", "location_type", "city", "status"]
    search_fields = ["name", "address"]
    list_filter = ["location_type", "status", "company"]


@admin.register(Route)
class RouteAdmin(admin.ModelAdmin):
    list_display = ["route_code", "name", "company", "origin_location", "destination_location", "standard_distance_km", "status"]
    search_fields = ["route_code", "name"]
    list_filter = ["status", "company"]


@admin.register(Contract)
class ContractAdmin(admin.ModelAdmin):
    list_display = ["contract_no", "company", "customer", "contract_type", "start_date", "end_date", "status"]
    search_fields = ["contract_no", "customer__name"]
    list_filter = ["contract_type", "status", "company"]


@admin.register(RateCard)
class RateCardAdmin(admin.ModelAdmin):
    list_display = ["id", "contract", "valid_from", "valid_to", "status"]
    list_filter = ["status"]


@admin.register(RateCardLine)
class RateCardLineAdmin(admin.ModelAdmin):
    list_display = ["rate_card", "charge_type", "route", "vehicle_type", "unit", "rate"]
    list_filter = ["charge_type", "unit"]


@admin.register(Incident)
class IncidentAdmin(admin.ModelAdmin):
    list_display = ["id", "company", "incident_type", "occurred_at", "driver", "vehicle"]
    search_fields = ["description"]
    list_filter = ["incident_type", "company"]
