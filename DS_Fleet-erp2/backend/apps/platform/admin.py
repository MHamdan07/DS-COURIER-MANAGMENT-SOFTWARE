from django.contrib import admin
from apps.platform.models import (
    AlertType,
    ApprovalRequest,
    ApprovalRule,
    ApprovalStep,
    AuditLog,
    Branch,
    BusinessUnit,
    Company,
    CostCentre,
    Currency,
    Department,
    FinancialPeriod,
    IntegrationEvent,
    LoginHistory,
    Notification,
    NumberSequence,
    Permission,
    RecordPermission,
    Role,
    RolePermission,
    Setting,
    TaxCode,
    User,
    UserRoleAssignment,
)


@admin.register(Currency)
class CurrencyAdmin(admin.ModelAdmin):
    list_display = ("code", "name", "decimal_places")
    search_fields = ("code", "name")


@admin.register(Company)
class CompanyAdmin(admin.ModelAdmin):
    list_display = ("code", "name", "base_currency", "fiscal_year_start_month", "status")
    search_fields = ("code", "name", "tax_registration_no")
    list_filter = ("status",)


@admin.register(Branch)
class BranchAdmin(admin.ModelAdmin):
    list_display = ("code", "name", "company", "branch_type", "status")
    search_fields = ("code", "name")
    list_filter = ("branch_type", "status", "company")


@admin.register(Department)
class DepartmentAdmin(admin.ModelAdmin):
    list_display = ("code", "name", "company", "status")
    search_fields = ("code", "name")
    list_filter = ("company", "status")


@admin.register(User)
class UserAdmin(admin.ModelAdmin):
    list_display = ("email", "full_name", "department", "status", "created_at")
    search_fields = ("email", "full_name")
    list_filter = ("status",)


@admin.register(Role)
class RoleAdmin(admin.ModelAdmin):
    list_display = ("code", "name", "is_system", "status")
    search_fields = ("code", "name")


@admin.register(Permission)
class PermissionAdmin(admin.ModelAdmin):
    list_display = ("code", "module", "action")
    search_fields = ("code", "module")
    list_filter = ("module", "action")


@admin.register(AuditLog)
class AuditLogAdmin(admin.ModelAdmin):
    list_display = ("action", "entity_type", "entity_id", "user", "company", "created_at")
    search_fields = ("entity_type", "action")
    list_filter = ("action", "entity_type")
    readonly_fields = [f.name for f in AuditLog._meta.fields]


@admin.register(NumberSequence)
class NumberSequenceAdmin(admin.ModelAdmin):
    list_display = ("document_type", "company", "branch", "prefix", "next_number", "reset_policy", "fiscal_year")
    list_filter = ("company", "document_type", "reset_policy")


@admin.register(Setting)
class SettingAdmin(admin.ModelAdmin):
    list_display = ("setting_key", "company", "setting_value")
    search_fields = ("setting_key",)


admin.site.register(BusinessUnit)
admin.site.register(CostCentre)
admin.site.register(FinancialPeriod)
admin.site.register(TaxCode)
admin.site.register(RolePermission)
admin.site.register(UserRoleAssignment)
admin.site.register(RecordPermission)
admin.site.register(LoginHistory)
admin.site.register(ApprovalRule)
admin.site.register(ApprovalRequest)
admin.site.register(ApprovalStep)
admin.site.register(AlertType)
admin.site.register(Notification)
admin.site.register(IntegrationEvent)
