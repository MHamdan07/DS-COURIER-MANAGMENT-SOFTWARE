from django.urls import include, path
from rest_framework.routers import DefaultRouter
from .views import (
    ApprovalRequestViewSet,
    ApprovalRuleViewSet,
    AuditLogViewSet,
    BranchViewSet,
    BusinessUnitViewSet,
    CompanyViewSet,
    CostCentreViewSet,
    CurrencyViewSet,
    DepartmentViewSet,
    FinancialPeriodViewSet,
    IntegrationEventViewSet,
    LoginHistoryViewSet,
    NotificationViewSet,
    NumberSequenceViewSet,
    PermissionViewSet,
    RoleViewSet,
    SettingViewSet,
    TaxCodeViewSet,
    UserProfileMeView,
    UserRoleAssignmentViewSet,
    UserViewSet,
    ModuleToggleView,
    RequirePasswordChangeToggleView,
    CompletePasswordChangeView,
)

router = DefaultRouter()
router.register(r"currencies", CurrencyViewSet, basename="currency")
router.register(r"companies", CompanyViewSet, basename="company")
router.register(r"business-units", BusinessUnitViewSet, basename="business-unit")
router.register(r"branches", BranchViewSet, basename="branch")
router.register(r"departments", DepartmentViewSet, basename="department")
router.register(r"cost-centres", CostCentreViewSet, basename="cost-centre")
router.register(r"financial-periods", FinancialPeriodViewSet, basename="financial-period")
router.register(r"tax-codes", TaxCodeViewSet, basename="tax-code")
router.register(r"users", UserViewSet, basename="user")
router.register(r"roles", RoleViewSet, basename="role")
router.register(r"permissions", PermissionViewSet, basename="permission")
router.register(r"user-role-assignments", UserRoleAssignmentViewSet, basename="user-role-assignment")
router.register(r"audit-logs", AuditLogViewSet, basename="audit-log")
router.register(r"login-history", LoginHistoryViewSet, basename="login-history")
router.register(r"integration-events", IntegrationEventViewSet, basename="integration-event")
router.register(r"approval-rules", ApprovalRuleViewSet, basename="approval-rule")
router.register(r"approval-requests", ApprovalRequestViewSet, basename="approval-request")
router.register(r"number-sequences", NumberSequenceViewSet, basename="number-sequence")
router.register(r"settings", SettingViewSet, basename="setting")
router.register(r"notifications", NotificationViewSet, basename="notification")

urlpatterns = [
    path("me/", UserProfileMeView.as_view(), name="user-me"),
    path("me/complete-password-change/", CompletePasswordChangeView.as_view(), name="user-me-complete-password-change"),
    path("system-parameters/require-password-change/", RequirePasswordChangeToggleView.as_view(), name="system-parameters-require-password-change"),
    path("modules/<str:module_name>/toggle/", ModuleToggleView.as_view(), name="module-toggle"),
    path("settings/toggle-crm/", ModuleToggleView.as_view(), {"module_name": "crm"}, name="settings-toggle-crm"),
    path("", include(router.urls)),
]
