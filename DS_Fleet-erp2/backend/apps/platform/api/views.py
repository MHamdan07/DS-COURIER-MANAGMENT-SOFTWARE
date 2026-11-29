import uuid
from django.conf import settings
from django.utils import timezone
from drf_spectacular.utils import extend_schema
from rest_framework import exceptions, permissions, status, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response
from rest_framework.views import APIView
from core.exceptions import BusinessRuleViolation, PermissionDeniedError
from core.permissions import can
from core.scoping import scope_queryset
from apps.platform.services.settings_service import (
    get_setting,
    set_setting,
    is_crm_enabled,
    is_first_login_password_change_required,
)
from apps.platform.models import (
    ApprovalRequest,
    ApprovalRule,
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
    Role,
    Setting,
    TaxCode,
    User,
    UserRoleAssignment,
)
from apps.platform.permissions import (
    CanReadApprovals,
    CanReadAudit,
    CanReadIntegrations,
    CanReadPlatform,
    CanReadUsers,
    CanWriteApprovals,
    CanWritePlatform,
    CanWriteUsers,
    CanManageFinancialPeriods,
    CanManageTaxCodes,
    CanViewTaxCodeInvoices,
)

from apps.platform.selectors import (
    get_user_active_role_assignments,
    get_user_companies,
    get_user_permissions,
    get_user_profile,
)
from apps.platform.services.approval_service import act_on_approval, submit_for_approval
from .serializers import (
    ApprovalActionSerializer,
    ApprovalRequestSerializer,
    ApprovalRuleSerializer,
    AuditLogSerializer,
    BranchSerializer,
    BusinessUnitSerializer,
    CompanySerializer,
    CostCentreSerializer,
    CurrencySerializer,
    DepartmentSerializer,
    FinancialPeriodSerializer,
    IntegrationEventSerializer,
    LoginHistorySerializer,
    NotificationSerializer,
    NumberSequenceSerializer,
    PermissionSerializer,
    RoleSerializer,
    SettingSerializer,
    TaxCodeSerializer,
    UserProfileMeSerializer,
    UserSerializer,
    UserRoleAssignmentSerializer,
)


class UserProfileMeView(APIView):
    """
    Returns current authenticated user profile, active roles,
    effective permissions, and authorized companies/branches.
    """

    permission_classes = [permissions.IsAuthenticated]

    @extend_schema(responses={200: UserProfileMeSerializer})
    def get(self, request):
        user = request.user
        user_id = user.id
        profile = get_user_profile(user_id)
        if not profile:
            raise exceptions.PermissionDenied("User account is not registered in the system.")
        if getattr(profile, "status", "") == "invited":
            if not getattr(profile, "must_change_password", False):
                profile.status = "active"
                profile.save(update_fields=["status", "updated_at"])
        elif not getattr(profile, "is_active", True) or getattr(profile, "status", "active") not in ("active", "invited"):
            raise exceptions.PermissionDenied("User account is inactive.")


        assignments = list(get_user_active_role_assignments(user_id))
        roles = sorted(list({a.role.code for a in assignments if getattr(a, "role", None)}))
        perms = sorted(list(get_user_permissions(user_id)))

        companies = [
            {
                "id": str(c.id),
                "code": c.code,
                "name": c.name,
                "tax_registration_no": c.tax_registration_no,
                "ntn": getattr(c, "ntn", None),
                "strn": getattr(c, "strn", None),
                "bank_name": getattr(c, "bank_name", None),
                "bank_account_title": getattr(c, "bank_account_title", None),
                "bank_account_no": getattr(c, "bank_account_no", None),
                "bank_iban": getattr(c, "bank_iban", None),
            }
            for c in get_user_companies(user_id)
        ]

        branches = []
        for a in assignments:
            if a.branch:
                branches.append(
                    {
                        "id": str(a.branch.id),
                        "code": a.branch.code,
                        "name": a.branch.name,
                        "company_id": str(a.company_id) if a.company_id else None,
                    }
                )

        company_id = None
        if profile.department and profile.department.company_id:
            company_id = profile.department.company_id
        elif assignments and assignments[0].company_id:
            company_id = assignments[0].company_id
        elif companies:
            try:
                company_id = uuid.UUID(str(companies[0]["id"]))
            except (ValueError, TypeError):
                company_id = None

        currency_code = get_setting("currency_code", company_id) or "PKR"
        tz = get_setting("timezone", company_id) or "Asia/Karachi"
        date_fmt = get_setting("date_format", company_id) or "DD/MM/YYYY"
        time_fmt = get_setting("time_format", company_id) or "12h"

        data = {
            "id": str(user_id),
            "email": profile.email,
            "full_name": profile.full_name,
            "phone": profile.phone,
            "status": profile.status,
            "must_change_password": bool(getattr(profile, "must_change_password", False)),
            "department": profile.department.name if profile.department else None,
            "roles": roles,
            "permissions": perms,
            "companies": companies,
            "branches": branches,
            "crm_enabled": is_crm_enabled(),
            "settings": {
                "currency_code": str(currency_code),
                "timezone": str(tz),
                "date_format": str(date_fmt),
                "time_format": str(time_fmt),
                "crm_enabled": is_crm_enabled(),
            },
        }
        return Response(data, status=status.HTTP_200_OK)


class CurrencyViewSet(viewsets.ModelViewSet):
    queryset = Currency.objects.all().order_by("code")
    serializer_class = CurrencySerializer

    def get_permissions(self):
        if self.action in ["list", "retrieve"]:
            return [permissions.IsAuthenticated()]
        return [CanWritePlatform()]


class CompanyViewSet(viewsets.ModelViewSet):
    serializer_class = CompanySerializer

    def get_queryset(self):
        return scope_queryset(Company.objects.all().order_by("code"), self.request.user, company_field="id")

    def get_permissions(self):
        if self.action in ["list", "retrieve"]:
            return [CanReadPlatform()]
        return [CanWritePlatform()]


class BusinessUnitViewSet(viewsets.ModelViewSet):
    serializer_class = BusinessUnitSerializer

    def get_queryset(self):
        return scope_queryset(BusinessUnit.objects.all(), self.request.user)

    def get_permissions(self):
        if self.action in ["list", "retrieve"]:
            return [CanReadPlatform()]
        return [CanWritePlatform()]


class BranchViewSet(viewsets.ModelViewSet):
    serializer_class = BranchSerializer

    def get_queryset(self):
        return scope_queryset(Branch.objects.all().order_by("code"), self.request.user, branch_field="id")

    def get_permissions(self):
        if self.action in ["list", "retrieve"]:
            return [permissions.IsAuthenticated()]
        return [CanWritePlatform()]


class DepartmentViewSet(viewsets.ModelViewSet):
    serializer_class = DepartmentSerializer

    def get_queryset(self):
        return scope_queryset(Department.objects.all(), self.request.user)

    def get_permissions(self):
        if self.action in ["list", "retrieve"]:
            return [permissions.IsAuthenticated()]
        return [CanWritePlatform()]


class CostCentreViewSet(viewsets.ModelViewSet):
    serializer_class = CostCentreSerializer

    def get_queryset(self):
        return scope_queryset(CostCentre.objects.all(), self.request.user)

    def get_permissions(self):
        if self.action in ["list", "retrieve"]:
            return [CanReadPlatform()]
        return [CanWritePlatform()]


class FinancialPeriodViewSet(viewsets.ModelViewSet):
    serializer_class = FinancialPeriodSerializer

    def get_queryset(self):
        return scope_queryset(FinancialPeriod.objects.all(), self.request.user)

    def get_permissions(self):
        if self.action in ["list", "retrieve"]:
            return [permissions.IsAuthenticated()]
        return [CanManageFinancialPeriods()]


class TaxCodeViewSet(viewsets.ModelViewSet):
    serializer_class = TaxCodeSerializer

    def get_queryset(self):
        return scope_queryset(TaxCode.objects.all(), self.request.user)

    def get_permissions(self):
        if self.action in ["list", "retrieve"]:
            return [permissions.IsAuthenticated()]
        if self.action == "invoices":
            return [CanViewTaxCodeInvoices()]
        return [CanManageTaxCodes()]

    @action(detail=True, methods=["get"], url_path="invoices")
    def invoices(self, request, pk=None):
        tax_code = self.get_object()
        from apps.billing.models import InvoiceLine

        lines = (
            InvoiceLine.objects.filter(tax_code=tax_code, invoice__company=tax_code.company)
            .select_related("invoice", "invoice__customer")
            .order_by("-invoice__invoice_date", "-invoice__created_at")
        )

        data = [
            {
                "line_id": str(line.id),
                "invoice_id": str(line.invoice.id),
                "invoice_no": line.invoice.invoice_no,
                "invoice_date": str(line.invoice.invoice_date) if line.invoice.invoice_date else None,
                "customer_id": str(line.invoice.customer.id) if line.invoice.customer else None,
                "customer_name": line.invoice.customer.name if line.invoice.customer else "—",
                "status": line.invoice.status,
                "line_description": line.description,
                "taxable_amount": str(round(line.amount - line.discount_amount, 2)),
                "tax_rate": str(line.effective_tax_rate),
                "tax_amount": str(line.tax_amount),
                "line_total": str(line.line_total),
            }
            for line in lines
        ]
        return Response(data, status=status.HTTP_200_OK)

    def perform_create(self, serializer):
        instance = serializer.save()
        from core.middleware import get_client_ip
        AuditLog.objects.create(
            company=instance.company,
            user=self.request.user if getattr(self.request.user, "is_authenticated", False) else None,
            action="create",
            entity_type="TaxCode",
            entity_id=instance.id,
            old_values=None,
            new_values={
                "code": instance.code,
                "name": instance.name,
                "rate_percent": str(instance.rate_percent),
                "tax_authority": instance.tax_authority,
                "valid_from": str(instance.valid_from) if instance.valid_from else None,
                "valid_to": str(instance.valid_to) if instance.valid_to else None,
                "status": instance.status,
            },
            ip_address=get_client_ip(self.request),
        )

    def perform_update(self, serializer):
        old_instance = self.get_object()
        old_values = {
            "code": old_instance.code,
            "name": old_instance.name,
            "rate_percent": str(old_instance.rate_percent),
            "tax_authority": old_instance.tax_authority,
            "valid_from": str(old_instance.valid_from) if old_instance.valid_from else None,
            "valid_to": str(old_instance.valid_to) if old_instance.valid_to else None,
            "status": old_instance.status,
        }
        instance = serializer.save()
        new_values = {
            "code": instance.code,
            "name": instance.name,
            "rate_percent": str(instance.rate_percent),
            "tax_authority": instance.tax_authority,
            "valid_from": str(instance.valid_from) if instance.valid_from else None,
            "valid_to": str(instance.valid_to) if instance.valid_to else None,
            "status": instance.status,
        }
        from core.middleware import get_client_ip
        AuditLog.objects.create(
            company=instance.company,
            user=self.request.user if getattr(self.request.user, "is_authenticated", False) else None,
            action="update",
            entity_type="TaxCode",
            entity_id=instance.id,
            old_values=old_values,
            new_values=new_values,
            ip_address=get_client_ip(self.request),
        )

    def perform_destroy(self, instance):
        old_values = {
            "code": instance.code,
            "name": instance.name,
            "rate_percent": str(instance.rate_percent),
            "tax_authority": instance.tax_authority,
            "valid_from": str(instance.valid_from) if instance.valid_from else None,
            "valid_to": str(instance.valid_to) if instance.valid_to else None,
            "status": instance.status,
        }
        entity_id = instance.id
        company = instance.company
        super().perform_destroy(instance)
        from core.middleware import get_client_ip
        AuditLog.objects.create(
            company=company,
            user=self.request.user if getattr(self.request.user, "is_authenticated", False) else None,
            action="delete",
            entity_type="TaxCode",
            entity_id=entity_id,
            old_values=old_values,
            new_values=None,
            ip_address=get_client_ip(self.request),
        )



class UserViewSet(viewsets.GenericViewSet, viewsets.mixins.ListModelMixin, viewsets.mixins.RetrieveModelMixin, viewsets.mixins.UpdateModelMixin):
    """
    User management endpoint.
    Only allows list, retrieve, and partial_update (PATCH full_name, phone, department).
    Creating and suspending users is managed through Supabase Admin.
    """

    queryset = User.objects.filter(deleted_at__isnull=True).select_related("department").order_by("email")
    serializer_class = UserSerializer
    http_method_names = ["get", "post", "patch", "head", "options"]

    def get_permissions(self):
        if self.action in ["list", "retrieve"]:
            return [CanReadUsers()]
        return [CanWriteUsers()]

    @action(detail=False, methods=["post"], url_path="invite")
    def invite(self, request):
        from apps.platform.services.admin_user_service import invite_user

        email = request.data.get("email")
        full_name = request.data.get("full_name")
        phone = request.data.get("phone", "")
        department_id = request.data.get("department") or request.data.get("department_id")
        company_id = request.data.get("company") or request.data.get("company_id")
        role_assignments = (
            request.data.get("role_assignments")
            or request.data.get("roles")
            or []
        )

        if not email or not full_name:
            return Response(
                {"detail": "Fields 'email' and 'full_name' are required."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        if phone:
            from core.validators import validate_phone_number
            try:
                phone = validate_phone_number(phone)
            except Exception as e:
                return Response({"detail": str(e)}, status=status.HTTP_400_BAD_REQUEST)

        if not company_id:
            company_id = getattr(request.user, "company_id", None)
            if not company_id:
                return Response(
                    {"detail": "Field 'company' is required."},
                    status=status.HTTP_400_BAD_REQUEST,
                )

        temp_password = request.data.get("temp_password") or request.data.get("temporary_password")

        try:
            user = invite_user(
                caller=request.user,
                company=company_id,
                email=email,
                full_name=full_name,
                phone=phone,
                department=department_id,
                role_assignments=role_assignments,
                temp_password=temp_password,
            )
            serializer = self.get_serializer(user)
            return Response(serializer.data, status=status.HTTP_201_CREATED)
        except (BusinessRuleViolation, PermissionDeniedError) as exc:
            msg = str(exc)
            if "429" in msg or "rate limit" in msg.lower():
                status_code = status.HTTP_429_TOO_MANY_REQUESTS
            elif isinstance(exc, PermissionDeniedError):
                status_code = status.HTTP_403_FORBIDDEN
            else:
                status_code = status.HTTP_400_BAD_REQUEST
            return Response({"detail": msg}, status=status_code)

    @action(detail=True, methods=["post"], url_path="resend-invite")
    def resend_invite(self, request, pk=None):
        from apps.platform.services.admin_user_service import resend_invite

        try:
            result = resend_invite(caller=request.user, user_id=pk)
            return Response(result, status=status.HTTP_200_OK)
        except (BusinessRuleViolation, PermissionDeniedError) as exc:
            status_code = (
                status.HTTP_403_FORBIDDEN
                if isinstance(exc, PermissionDeniedError)
                else status.HTTP_400_BAD_REQUEST
            )
            return Response({"detail": str(exc)}, status=status_code)

    @action(detail=True, methods=["post"], url_path="reset-password")
    def reset_password(self, request, pk=None):
        from apps.platform.services.admin_user_service import reset_user_password

        ip_address = request.META.get("HTTP_X_FORWARDED_FOR") or request.META.get("REMOTE_ADDR")
        if ip_address and "," in ip_address:
            ip_address = ip_address.split(",")[0].strip()

        try:
            result = reset_user_password(caller=request.user, user_id=pk, ip_address=ip_address)
            return Response(result, status=status.HTTP_200_OK)
        except (BusinessRuleViolation, PermissionDeniedError) as exc:
            status_code = (
                status.HTTP_403_FORBIDDEN
                if isinstance(exc, PermissionDeniedError)
                else status.HTTP_400_BAD_REQUEST
            )
            return Response({"detail": str(exc)}, status=status_code)

    @action(detail=True, methods=["post"], url_path="revoke-invite")
    def revoke_invite(self, request, pk=None):
        from apps.platform.services.admin_user_service import revoke_invite

        try:
            result = revoke_invite(caller=request.user, user_id=pk)
            return Response(result, status=status.HTTP_200_OK)
        except (BusinessRuleViolation, PermissionDeniedError) as exc:
            status_code = (
                status.HTTP_403_FORBIDDEN
                if isinstance(exc, PermissionDeniedError)
                else status.HTTP_400_BAD_REQUEST
            )
            return Response({"detail": str(exc)}, status=status_code)

    @action(detail=True, methods=["post"], url_path="suspend")
    def suspend(self, request, pk=None):
        from apps.platform.services.admin_user_service import suspend_user

        try:
            user = suspend_user(caller=request.user, user_id=pk)
            serializer = self.get_serializer(user)
            return Response(serializer.data, status=status.HTTP_200_OK)
        except (BusinessRuleViolation, PermissionDeniedError) as exc:
            status_code = (
                status.HTTP_403_FORBIDDEN
                if isinstance(exc, PermissionDeniedError)
                else status.HTTP_400_BAD_REQUEST
            )
            return Response({"detail": str(exc)}, status=status_code)

    @action(detail=True, methods=["post"], url_path="reactivate")
    def reactivate(self, request, pk=None):
        from apps.platform.services.admin_user_service import reactivate_user

        try:
            user = reactivate_user(caller=request.user, user_id=pk)
            serializer = self.get_serializer(user)
            return Response(serializer.data, status=status.HTTP_200_OK)
        except (BusinessRuleViolation, PermissionDeniedError) as exc:
            status_code = (
                status.HTTP_403_FORBIDDEN
                if isinstance(exc, PermissionDeniedError)
                else status.HTTP_400_BAD_REQUEST
            )
            return Response({"detail": str(exc)}, status=status_code)



class RoleViewSet(viewsets.ModelViewSet):
    queryset = Role.objects.all().order_by("code")
    serializer_class = RoleSerializer

    def get_permissions(self):
        if self.action in ["list", "retrieve"]:
            return [CanReadPlatform()]
        return [CanWritePlatform()]

    @action(detail=True, methods=["post"], url_path="toggle-permission")
    def toggle_permission(self, request, pk=None):
        from django.db import transaction
        from apps.platform.models import Permission, RolePermission, RolePermissionChangeLog, AuditLog
        from core.permissions import is_super_admin_user

        if not (getattr(request.user, "is_superuser", False) or is_super_admin_user(request.user)):
            return Response(
                {"detail": "Only Super Administrators can modify role permissions."},
                status=status.HTTP_403_FORBIDDEN,
            )

        role = self.get_object()
        if role.code == "super_admin":
            return Response(
                {"detail": "The super_admin role inherently possesses all permissions and cannot be modified."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        permission_code = request.data.get("permission_code")
        granted = request.data.get("granted")
        note = request.data.get("note", "")

        if not permission_code or granted is None:
            return Response(
                {"detail": "Fields 'permission_code' and 'granted' (boolean) are required."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        permission = Permission.objects.filter(code=permission_code).first()
        if not permission:
            return Response(
                {"detail": f"Permission '{permission_code}' not found in permissions registry."},
                status=status.HTTP_404_NOT_FOUND,
            )

        with transaction.atomic():
            if granted:
                rp, _ = RolePermission.objects.get_or_create(role=role, permission=permission)
                action_name = "grant"
            else:
                RolePermission.objects.filter(role=role, permission=permission).delete()
                action_name = "revoke"

            RolePermissionChangeLog.objects.create(
                role=role,
                permission=permission,
                changed_by=request.user,
                action=action_name,
                note=note or None,
            )

            AuditLog.objects.create(
                company=getattr(request.user, "company", None),
                branch=getattr(request.user, "branch", None),
                user=request.user,
                action="update",
                entity_type="RolePermission",
                entity_id=role.id,
                old_values={"permission": permission_code, "granted": not granted},
                new_values={"permission": permission_code, "granted": granted, "note": note},
            )

        # Maker-Checker Conflict Detection
        active_perms = set(
            RolePermission.objects.filter(role=role).values_list("permission__code", flat=True)
        )
        CONFLICT_RULES = [
            {
                "domain": "RRR / Requisitions",
                "maker": {"rrr:write"},
                "checker": {"approvals:write"},
                "message": "Role has both RRR write permissions and document approval rights (Maker-Checker conflict).",
            },
            {
                "domain": "Expenses / Trip Expenses",
                "maker": {"expenses:write", "trip_expenses:create"},
                "checker": {"approvals:write", "expenses:reconcile"},
                "message": "Role has both expense creation permissions and approval/reconciliation rights (Maker-Checker conflict).",
            },
            {
                "domain": "Driver Advances",
                "maker": {"advances:write", "advances:issue"},
                "checker": {"approvals:write"},
                "message": "Role has both driver advance issuing permissions and approval rights (Maker-Checker conflict).",
            },
            {
                "domain": "Maintenance & Work Orders",
                "maker": {"maintenance:write", "parts:issue"},
                "checker": {"approvals:write"},
                "message": "Role has both maintenance work order / parts issue permissions and approval rights (Maker-Checker conflict).",
            },
            {
                "domain": "Rate Cards",
                "maker": {"ratecards:create"},
                "checker": {"ratecards:activate"},
                "message": "Role has both rate card creation and activation permissions (Maker-Checker conflict).",
            },
            {
                "domain": "Customer Onboarding",
                "maker": {"customers:create"},
                "checker": {"customers:finance_fields"},
                "message": "Role has both customer creation and finance credit/tax approval permissions (Maker-Checker conflict).",
            },
            {
                "domain": "Billing & Invoices",
                "maker": {"billing:write"},
                "checker": {"approvals:write"},
                "message": "Role has both invoice generation and approval rights (Maker-Checker conflict).",
            },
            {
                "domain": "Fuel Logs",
                "maker": {"fuel:create", "fuel:write"},
                "checker": {"approvals:write"},
                "message": "Role has both fuel logging permissions and approval rights (Maker-Checker conflict).",
            },
        ]

        warnings = []
        for cr in CONFLICT_RULES:
            has_maker = bool(active_perms & cr["maker"])
            has_checker = bool(active_perms & cr["checker"])
            if has_maker and has_checker:
                warnings.append(cr["message"])

        return Response(
            {
                "detail": f"Permission '{permission_code}' successfully {'granted to' if granted else 'revoked from'} {role.name}.",
                "role": RoleSerializer(role).data,
                "permission_code": permission_code,
                "granted": bool(granted),
                "warning": "; ".join(warnings) if warnings else None,
                "warnings": warnings,
            },
            status=status.HTTP_200_OK,
        )



class PermissionViewSet(viewsets.ReadOnlyModelViewSet):
    queryset = Permission.objects.all().order_by("code")
    serializer_class = PermissionSerializer
    permission_classes = [CanReadPlatform]
    pagination_class = None


class UserRoleAssignmentViewSet(viewsets.ModelViewSet):
    serializer_class = UserRoleAssignmentSerializer

    def get_queryset(self):
        return scope_queryset(UserRoleAssignment.objects.all(), self.request.user)

    def get_permissions(self):
        if self.action in ["list", "retrieve"]:
            return [CanReadUsers()]
        return [CanWriteUsers()]


class AuditLogViewSet(viewsets.ReadOnlyModelViewSet):
    serializer_class = AuditLogSerializer
    permission_classes = [CanReadAudit]

    def get_queryset(self):
        return scope_queryset(AuditLog.objects.all(), self.request.user)


class LoginHistoryViewSet(viewsets.ReadOnlyModelViewSet):
    """
    Login history viewset.
    Users with 'audit:read' can see all records; regular users only see their own rows.
    """

    serializer_class = LoginHistorySerializer
    permission_classes = [permissions.IsAuthenticated]

    def get_queryset(self):
        user = self.request.user
        if getattr(user, "is_superuser", False) or can(user, "audit:read"):
            return LoginHistory.objects.all().order_by("-created_at")
        return LoginHistory.objects.filter(user_id=user.id).order_by("-created_at")


class IntegrationEventViewSet(viewsets.ReadOnlyModelViewSet):
    serializer_class = IntegrationEventSerializer
    permission_classes = [CanReadIntegrations]

    def get_queryset(self):
        return scope_queryset(IntegrationEvent.objects.all(), self.request.user)


class ApprovalRuleViewSet(viewsets.ModelViewSet):
    serializer_class = ApprovalRuleSerializer

    def get_queryset(self):
        return scope_queryset(ApprovalRule.objects.all(), self.request.user)

    def get_permissions(self):
        if self.action in ["list", "retrieve"]:
            return [CanReadApprovals()]
        return [CanWriteApprovals()]


class ApprovalRequestViewSet(viewsets.ModelViewSet):
    serializer_class = ApprovalRequestSerializer

    def get_queryset(self):
        user = self.request.user
        qs = scope_queryset(ApprovalRequest.objects.all(), user)
        if not user or not user.is_authenticated:
            return qs.none()

        from apps.platform.services.approval_service import is_super_admin_user
        from django.db.models import Q

        # Super Admin and Auditor see all
        if is_super_admin_user(user) or can(user, "audit:read"):
            return qs

        DOC_TYPE_PERM_MAP = {
            "rrr": "rrr:read",
            "job": "jobs:read",
            "dispatch": "dispatch:write",
            "trip": "trips:read",
            "invoice": "billing:read",
            "billing": "billing:read",
            "expense": "expenses:read",
            "expenses": "expenses:read",
            "fuel": "fuel:read",
            "fuel_log": "fuel:read",
            "maintenance": "maintenance:read",
            "job_card": "maintenance:read",
            "maintenance_job_card": "maintenance:read",
            "work_order": "maintenance:read",
            "requisition": "inventory:read",
            "purchase": "inventory:read",
            "advance": "advances:write",
            "rate_card": "rates:read",
        }

        allowed_doc_types = [
            dt for dt, perm in DOC_TYPE_PERM_MAP.items()
            if can(user, perm)
        ]

        now = timezone.now().date()
        user_roles = UserRoleAssignment.objects.filter(
            user=user,
            valid_from__lte=now,
        ).filter(
            Q(valid_to__isnull=True) | Q(valid_to__gte=now)
        ).values_list("role_id", flat=True)

        user_dept_id = getattr(user, "department_id", None)

        approver_rules = ApprovalRule.objects.filter(
            status="active"
        ).filter(
            Q(approver_type="user", approver_user=user) |
            (Q(approver_type="department", approver_department_id=user_dept_id) if user_dept_id else Q(pk__in=[])) |
            Q(approver_type="role", approver_role_id__in=user_roles) |
            Q(approver_type__isnull=True, approver_role_id__in=user_roles)
        )
        approvable_doc_types = set(approver_rules.values_list("document_type", flat=True))
        all_visible_doc_types = set(allowed_doc_types) | approvable_doc_types

        if self.action == "list":
            return qs.filter(
                Q(requested_by=user) | Q(document_type__in=all_visible_doc_types)
            )

        return qs

    def get_permissions(self):
        if self.action in ["list", "retrieve"]:
            return [CanReadApprovals()]
        return [CanWriteApprovals()]

    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data

        appr_req = submit_for_approval(
            company_id=data["company"].id,
            branch_id=data["branch"].id if data.get("branch") else None,
            document_type=data["document_type"],
            document_id=data["document_id"],
            amount=data["amount"],
            requested_by=request.user,
        )
        return Response(
            self.get_serializer(appr_req).data,
            status=status.HTTP_201_CREATED,
        )

    @extend_schema(
        request=ApprovalActionSerializer,
        responses={200: ApprovalRequestSerializer},
    )
    @action(detail=True, methods=["post"], url_path="act")
    def act(self, request, pk=None):
        serializer = ApprovalActionSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        client_ip = request.META.get("HTTP_X_FORWARDED_FOR")
        if client_ip:
            client_ip = client_ip.split(",")[0].strip()
        else:
            client_ip = request.META.get("REMOTE_ADDR")

        req = act_on_approval(
            request_id=pk,
            action=serializer.validated_data["action"],
            comment=serializer.validated_data.get("comment"),
            actor=request.user,
            self_override=serializer.validated_data.get("self_override", False),
            ip_address=client_ip,
        )
        return Response(self.get_serializer(req).data, status=status.HTTP_200_OK)


class NumberSequenceViewSet(viewsets.ModelViewSet):
    serializer_class = NumberSequenceSerializer

    def get_queryset(self):
        return scope_queryset(NumberSequence.objects.all(), self.request.user)

    def get_permissions(self):
        if self.action in ["list", "retrieve"]:
            return [CanReadPlatform()]
        return [CanWritePlatform()]


class SettingViewSet(viewsets.ModelViewSet):
    serializer_class = SettingSerializer

    def get_queryset(self):
        if self.action in ["list", "retrieve"]:
            company_qs = scope_queryset(Setting.objects.all(), self.request.user)
            global_qs = Setting.objects.filter(company_id__isnull=True)
            return (company_qs | global_qs).distinct().order_by("setting_key")
        return scope_queryset(Setting.objects.all(), self.request.user)

    def get_permissions(self):
        if self.action in ["list", "retrieve"]:
            return [CanReadPlatform()]
        return [CanWritePlatform()]


class NotificationViewSet(viewsets.ReadOnlyModelViewSet):
    serializer_class = NotificationSerializer
    permission_classes = [permissions.IsAuthenticated]

    def get_queryset(self):
        qs = Notification.objects.filter(user_id=self.request.user.id).order_by("-created_at")
        unread = self.request.query_params.get("unread")
        if unread in ("true", "True", "1"):
            qs = qs.filter(read_at__isnull=True)
        return qs

    @action(detail=False, methods=["post"], url_path="mark-all-read")
    def mark_all_read(self, request):
        now = timezone.now()
        count = Notification.objects.filter(
            user_id=request.user.id,
            read_at__isnull=True,
        ).update(read_at=now, updated_at=now)
        return Response(
            {"status": "all_read", "marked_read": count, "unread_count": 0},
            status=status.HTTP_200_OK,
        )

    @action(detail=True, methods=["post"], url_path="read")
    def mark_read(self, request, pk=None):
        notif = self.get_object()
        notif.read_at = timezone.now()
        notif.save(update_fields=["read_at", "updated_at"])
        return Response({"status": "read", "read_at": notif.read_at}, status=status.HTTP_200_OK)

    @action(detail=True, methods=["post"], url_path="mark-read")
    def mark_read_alias(self, request, pk=None):
        return self.mark_read(request, pk=pk)


class ModuleToggleView(APIView):
    """
    Toggle platform module on/off. Super Admin only via platform:modules permission.
    """

    permission_classes = [permissions.IsAuthenticated]

    def get(self, request, module_name=None):
        if not can(request.user, "platform:modules"):
            raise exceptions.PermissionDenied("You do not have permission to view platform modules.")
        return Response({"module": "crm", "crm_enabled": is_crm_enabled()}, status=status.HTTP_200_OK)

    def post(self, request, module_name=None):
        if not can(request.user, "platform:modules"):
            raise exceptions.PermissionDenied("You do not have permission to manage platform modules.")

        mod = module_name or request.data.get("module") or "crm"
        if mod != "crm":
            return Response({"detail": f"Unknown module '{mod}'."}, status=status.HTTP_400_BAD_REQUEST)

        enabled = request.data.get("enabled")
        if enabled is None:
            return Response({"detail": "'enabled' boolean is required."}, status=status.HTTP_400_BAD_REQUEST)
        enabled = bool(enabled)

        old_val = is_crm_enabled()
        set_setting("crm_enabled", enabled)

        from core.middleware import get_client_ip
        AuditLog.objects.create(
            company=getattr(request.user, "company", None),
            user=request.user,
            action="update",
            entity_type="Module – CRM",
            entity_id=request.user.id,
            old_values={"enabled": old_val},
            new_values={"enabled": enabled},
            ip_address=get_client_ip(request),
        )

        return Response({"module": "crm", "crm_enabled": enabled}, status=status.HTTP_200_OK)


class RequirePasswordChangeToggleView(APIView):
    """
    Get or toggle 'require_password_change_on_first_login' system parameter.
    Super Admin only (checked via is_super_admin_user or is_superuser).
    """

    permission_classes = [permissions.IsAuthenticated]

    def get(self, request):
        from apps.platform.services.approval_service import is_super_admin_user
        if not (is_super_admin_user(request.user) or getattr(request.user, "is_superuser", False)):
            raise exceptions.PermissionDenied("Only Super Admin can access this system parameter.")
        return Response({
            "key": "require_password_change_on_first_login",
            "required": is_first_login_password_change_required(),
        }, status=status.HTTP_200_OK)

    def post(self, request):
        from apps.platform.services.approval_service import is_super_admin_user
        if not (is_super_admin_user(request.user) or getattr(request.user, "is_superuser", False)):
            raise exceptions.PermissionDenied("Only Super Admin can manage this system parameter.")

        enabled = request.data.get("enabled")
        if enabled is None:
            return Response({"detail": "'enabled' boolean is required."}, status=status.HTTP_400_BAD_REQUEST)
        enabled = bool(enabled)

        old_val = is_first_login_password_change_required()
        set_setting("require_password_change_on_first_login", enabled)

        from core.middleware import get_client_ip
        AuditLog.objects.create(
            company=getattr(request.user, "company", None),
            user=request.user,
            action="update",
            entity_type="SystemParameter – RequirePasswordChange",
            entity_id=request.user.id,
            old_values={"enabled": old_val},
            new_values={"enabled": enabled},
            ip_address=get_client_ip(request),
        )

        return Response({
            "key": "require_password_change_on_first_login",
            "required": enabled,
        }, status=status.HTTP_200_OK)


class CompletePasswordChangeView(APIView):
    """
    Called after authenticated user updates their password on first login.
    Clears must_change_password and transitions invited -> active.
    """

    permission_classes = [permissions.IsAuthenticated]

    def post(self, request):
        from apps.platform.services.admin_user_service import complete_password_change
        try:
            new_password = request.data.get("new_password") or request.data.get("password")
            temp_password = request.data.get("temp_password")
            result = complete_password_change(
                user=request.user,
                new_password=new_password,
                temp_password=temp_password,
            )
            return Response(result, status=status.HTTP_200_OK)
        except Exception as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_400_BAD_REQUEST)

