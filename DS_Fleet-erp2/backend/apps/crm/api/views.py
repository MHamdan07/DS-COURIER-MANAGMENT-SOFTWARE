import uuid
from datetime import timedelta
from decimal import Decimal
from zoneinfo import ZoneInfo
from django.conf import settings
from django.db.models import Count, Sum, Q
from django.utils import timezone
from rest_framework import viewsets, permissions, status, exceptions
from rest_framework.decorators import action
from rest_framework.response import Response
from rest_framework.views import APIView

from core.permissions import can
from core.exceptions import BusinessRuleViolation, NotFoundError, PermissionDeniedError
from apps.crm.models import (
    Lead,
    Activity,
    LeadStage,
    LeadStageHistory,
    ActivityStatus,
)
from apps.crm.services import (
    create_lead,
    update_lead,
    change_lead_stage,
    link_lead_to_customer,
    check_duplicates,
    create_activity,
    update_activity,
    delete_activity,
    get_customer_360_data,
)
from apps.crm.api.serializers import (
    LeadListSerializer,
    LeadDetailSerializer,
    LeadCreateUpdateSerializer,
    LeadStageChangeSerializer,
    LeadLinkCustomerSerializer,
    ActivityListSerializer,
)


from apps.platform.services.settings_service import is_crm_enabled
from apps.crm.utils import get_user_company, get_user_branch


def ensure_crm_enabled():
    if not is_crm_enabled():
        raise exceptions.NotFound("CRM module is disabled.")


class LeadViewSet(viewsets.ModelViewSet):
    """
    CRUD and workflow management for commercial leads.
    """

    permission_classes = [permissions.IsAuthenticated]

    def initial(self, request, *args, **kwargs):
        super().initial(request, *args, **kwargs)
        ensure_crm_enabled()

    def get_queryset(self):
        user = self.request.user
        if not can(user, "crm:read"):
            raise exceptions.PermissionDenied("You do not have permission to view CRM leads.")

        qs = Lead.objects.all().select_related("owner", "customer", "branch", "company")

        # Company tenancy scoping
        user_company = get_user_company(user)
        if user_company:
            qs = qs.filter(company=user_company)
        else:
            qs = qs.none()

        # Visibility scoping: users without crm:manage_all see only their own leads
        if not can(user, "crm:manage_all"):
            qs = qs.filter(owner=user)

        # Filters
        stage = self.request.query_params.get("stage")
        if stage:
            qs = qs.filter(stage=stage)

        temperature = self.request.query_params.get("temperature")
        if temperature:
            qs = qs.filter(temperature=temperature)

        owner_id = self.request.query_params.get("owner_id")
        if owner_id:
            qs = qs.filter(owner_id=owner_id)

        source = self.request.query_params.get("source")
        if source:
            qs = qs.filter(source=source)

        search = self.request.query_params.get("search")
        if search and search.strip():
            s = search.strip()
            qs = qs.filter(
                Q(company_name__icontains=s)
                | Q(contact_person__icontains=s)
                | Q(lead_no__icontains=s)
                | Q(phone__icontains=s)
                | Q(email__icontains=s)
            )

        return qs.order_by("-created_at")

    def get_serializer_class(self):
        if self.action in ["retrieve"]:
            return LeadDetailSerializer
        return LeadListSerializer

    def list(self, request, *args, **kwargs):
        qs = self.filter_queryset(self.get_queryset())
        page = self.paginate_queryset(qs)

        total_leads = qs.count()
        hot_leads = qs.filter(temperature="Hot").count()
        open_stages = [
            LeadStage.NEW.value,
            LeadStage.CONTACTED.value,
            LeadStage.REQUIREMENT_GATHERED.value,
            LeadStage.QUOTATION_SENT.value,
            LeadStage.NEGOTIATION.value,
        ]
        open_pipeline_val = qs.filter(stage__in=open_stages).aggregate(
            v=Sum("est_monthly_value")
        )["v"] or Decimal("0.00")

        now = timezone.now()
        lead_ids = qs.values_list("id", flat=True)
        overdue_followups = Activity.objects.filter(
            lead_id__in=lead_ids, status="open", due_at__lt=now
        ).count()

        summary = {
            "total_leads": total_leads,
            "hot_leads": hot_leads,
            "open_pipeline_value": str(open_pipeline_val),
            "overdue_followups": overdue_followups,
        }

        if page is not None:
            serializer = self.get_serializer(page, many=True)
            resp = self.get_paginated_response(serializer.data)
            resp.data["summary"] = summary
            return resp

        serializer = self.get_serializer(qs, many=True)
        return Response({
            "results": serializer.data,
            "count": total_leads,
            "summary": summary,
        })

    def create(self, request, *args, **kwargs):
        if not can(request.user, "crm:write"):
            raise exceptions.PermissionDenied("You do not have permission to create CRM leads.")

        serializer = LeadCreateUpdateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data

        # If user cannot manage all leads, force self as owner
        if not can(request.user, "crm:manage_all"):
            data["owner_id"] = request.user.id

        try:
            lead = create_lead(data, user=request.user)
            out = LeadDetailSerializer(lead)
            return Response(out.data, status=status.HTTP_201_CREATED)
        except BusinessRuleViolation as e:
            return Response({"detail": str(e)}, status=status.HTTP_400_BAD_REQUEST)

    def update(self, request, *args, **kwargs):
        if not can(request.user, "crm:write"):
            raise exceptions.PermissionDenied("You do not have permission to edit CRM leads.")

        lead = self.get_object()

        # If user lacks crm:manage_all, they cannot edit leads owned by other users
        if not can(request.user, "crm:manage_all") and lead.owner_id != request.user.id:
            raise exceptions.PermissionDenied("You do not have permission to edit leads owned by other users.")

        serializer = LeadCreateUpdateSerializer(data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data

        if "owner_id" in data:
            if data["owner_id"] != lead.owner_id:
                if not can(request.user, "crm:manage_all"):
                    raise exceptions.PermissionDenied("Only users with crm:manage_all can reassign lead owner.")
            else:
                # If unchanged, do not trigger redundant owner reassignment history/logging
                data.pop("owner_id", None)

        try:
            updated = update_lead(lead.id, data, user=request.user)
            out = LeadDetailSerializer(updated)
            return Response(out.data, status=status.HTTP_200_OK)
        except BusinessRuleViolation as e:
            return Response({"detail": str(e)}, status=status.HTTP_400_BAD_REQUEST)

    def partial_update(self, request, *args, **kwargs):
        return self.update(request, *args, **kwargs)

    def destroy(self, request, *args, **kwargs):
        if not can(request.user, "crm:write"):
            raise exceptions.PermissionDenied("You do not have permission to delete CRM leads.")

        lead = self.get_object()
        from apps.platform.models import AuditLog
        AuditLog.objects.create(
            company=lead.company,
            branch=lead.branch,
            user=request.user,
            action="delete",
            entity_type=f"Lead – {lead.lead_no}",
            entity_id=lead.id,
            old_values={"lead_no": lead.lead_no, "company_name": lead.company_name},
        )
        lead.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)

    @action(detail=True, methods=["post"], url_path="stage")
    def set_stage(self, request, pk=None):
        if not can(request.user, "crm:write"):
            raise exceptions.PermissionDenied("You do not have permission to change lead stage.")

        lead = self.get_object()
        serializer = LeadStageChangeSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        v = serializer.validated_data

        try:
            updated = change_lead_stage(
                lead_id=lead.id,
                to_stage=v["to_stage"],
                lost_reason=v.get("lost_reason"),
                lost_reason_details=v.get("lost_reason_details"),
                notes=v.get("notes", ""),
                user=request.user,
            )
            return Response(LeadDetailSerializer(updated).data, status=status.HTTP_200_OK)
        except BusinessRuleViolation as e:
            return Response({"detail": str(e)}, status=status.HTTP_400_BAD_REQUEST)

    @action(detail=True, methods=["post"], url_path="link-customer")
    def link_customer(self, request, pk=None):
        if not can(request.user, "crm:convert"):
            raise exceptions.PermissionDenied("You do not have permission to link or convert leads.")

        lead = self.get_object()
        serializer = LeadLinkCustomerSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        customer_id = serializer.validated_data["customer_id"]

        try:
            updated = link_lead_to_customer(
                lead_id=lead.id,
                customer_id=customer_id,
                user=request.user,
                is_conversion=False,
            )
            return Response(LeadDetailSerializer(updated).data, status=status.HTTP_200_OK)
        except (BusinessRuleViolation, NotFoundError) as e:
            return Response({"detail": str(e)}, status=status.HTTP_400_BAD_REQUEST)

    @action(detail=True, methods=["post"], url_path="convert")
    def convert(self, request, pk=None):
        if not can(request.user, "crm:convert"):
            raise exceptions.PermissionDenied("You do not have permission to convert leads.")

        lead = self.get_object()
        serializer = LeadLinkCustomerSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        customer_id = serializer.validated_data["customer_id"]

        try:
            updated = link_lead_to_customer(
                lead_id=lead.id,
                customer_id=customer_id,
                user=request.user,
                is_conversion=True,
            )
            return Response(LeadDetailSerializer(updated).data, status=status.HTTP_200_OK)
        except (BusinessRuleViolation, NotFoundError) as e:
            return Response({"detail": str(e)}, status=status.HTTP_400_BAD_REQUEST)

    @action(detail=False, methods=["get", "post"], url_path="check-duplicates")
    def check_duplicate_records(self, request):
        if not can(request.user, "crm:read"):
            raise exceptions.PermissionDenied("You do not have permission to access CRM.")

        params = request.data if request.method == "POST" else request.query_params
        company_name = params.get("company_name")
        email = params.get("email")
        phone = params.get("phone")
        exclude_id_raw = params.get("exclude_lead_id")
        exclude_id = uuid.UUID(exclude_id_raw) if exclude_id_raw else None

        user_company = get_user_company(request.user)
        company_id = user_company.id if user_company else None

        result = check_duplicates(
            company_name=company_name,
            email=email,
            phone=phone,
            exclude_lead_id=exclude_id,
            company_id=company_id,
        )
        return Response(result, status=status.HTTP_200_OK)

    @action(detail=True, methods=["post"], url_path="add-note")
    def add_note(self, request, pk=None):
        if not can(request.user, "crm:write"):
            raise exceptions.PermissionDenied("You do not have permission to add notes.")
        lead = self.get_object()
        if not can(request.user, "crm:manage_all") and lead.owner_id != request.user.id:
            raise exceptions.PermissionDenied("You do not have permission to add notes to leads owned by other users.")

        notes = (request.data.get("notes") or request.data.get("note") or "").strip()
        if not notes:
            return Response({"detail": "Notes cannot be empty."}, status=status.HTTP_400_BAD_REQUEST)

        # Do NOT append to lead.notes (commercial summary notes).
        # Store as separate timeline entry in LeadStageHistory
        LeadStageHistory.objects.create(
            lead=lead,
            from_stage=lead.stage,
            to_stage=lead.stage,
            changed_by=request.user,
            notes=notes,
        )

        from apps.platform.models import AuditLog
        AuditLog.objects.create(
            company=lead.company,
            branch=lead.branch,
            user=request.user,
            action="update",
            entity_type=f"Lead – {lead.lead_no}",
            entity_id=lead.id,
            new_values={"note": notes},
        )
        return Response({"status": "ok", "notes": lead.notes}, status=status.HTTP_200_OK)

    @action(detail=False, methods=["get"], url_path="pipeline")
    def pipeline(self, request):
        """
        Returns Kanban board data: leads grouped by stage with column counts and total monthly values.
        """
        if not can(request.user, "crm:read"):
            raise exceptions.PermissionDenied("You do not have permission to view CRM pipeline.")

        qs = self.get_queryset()
        stages = [s.value for s in LeadStage]
        board = {}

        for st in stages:
            stage_leads = qs.filter(stage=st)
            total_val = stage_leads.aggregate(total=Sum("est_monthly_value"))["total"] or Decimal("0.00")
            count = stage_leads.count()
            serializer = LeadListSerializer(stage_leads, many=True)
            board[st] = {
                "stage": st,
                "count": count,
                "total_monthly_value": str(total_val),
                "leads": serializer.data,
            }

        return Response(board, status=status.HTTP_200_OK)


class ActivityViewSet(viewsets.ModelViewSet):
    """
    CRUD and execution for CRM follow-ups, calls, tasks and meetings.
    """

    permission_classes = [permissions.IsAuthenticated]
    serializer_class = ActivityListSerializer

    def initial(self, request, *args, **kwargs):
        super().initial(request, *args, **kwargs)
        ensure_crm_enabled()

    def get_queryset(self):
        user = self.request.user
        if not can(user, "crm:read"):
            raise exceptions.PermissionDenied("You do not have permission to view activities.")

        qs = Activity.objects.all().select_related("lead", "customer", "assigned_to")

        # Tenancy scoping: Activities scoped to user's company
        user_company = get_user_company(user)
        if user_company:
            qs = qs.filter(Q(company=user_company) | Q(lead__company=user_company))
        else:
            qs = qs.none()

        # Scoping: if not crm:manage_all, restrict to assigned_to or activities on own leads
        if not can(user, "crm:manage_all"):
            qs = qs.filter(Q(assigned_to=user) | Q(lead__owner=user))

        lead_id = self.request.query_params.get("lead_id")
        if lead_id:
            qs = qs.filter(lead_id=lead_id)

        customer_id = self.request.query_params.get("customer_id")
        if customer_id:
            qs = qs.filter(customer_id=customer_id)

        assigned_to = self.request.query_params.get("assigned_to")
        if assigned_to:
            qs = qs.filter(assigned_to_id=assigned_to)

        stat = self.request.query_params.get("status")
        if stat:
            qs = qs.filter(status=stat)

        # Tab filter for "My Follow-ups" (calculated in company timezone Asia/Karachi)
        tab = self.request.query_params.get("tab")
        now = timezone.now()
        karachi_tz = ZoneInfo("Asia/Karachi")
        now_karachi = now.astimezone(karachi_tz)
        today_start = now_karachi.replace(hour=0, minute=0, second=0, microsecond=0)
        today_end = today_start + timedelta(days=1)

        if tab == "overdue":
            qs = qs.filter(status="open", due_at__lt=now)
        elif tab == "today":
            qs = qs.filter(status="open", due_at__gte=today_start, due_at__lt=today_end)
        elif tab == "upcoming":
            qs = qs.filter(status="open", due_at__gte=today_end)

        return qs.order_by("due_at", "-created_at")

    def create(self, request, *args, **kwargs):
        if not can(request.user, "crm:write"):
            raise exceptions.PermissionDenied("You do not have permission to create activities.")

        data = request.data.copy()
        if not can(request.user, "crm:manage_all"):
            data["assigned_to_id"] = request.user.id
            data["assigned_to"] = request.user.id

        try:
            act = create_activity(data, user=request.user)
            return Response(ActivityListSerializer(act).data, status=status.HTTP_201_CREATED)
        except BusinessRuleViolation as e:
            return Response({"detail": str(e)}, status=status.HTTP_400_BAD_REQUEST)

    def update(self, request, *args, **kwargs):
        if not can(request.user, "crm:write"):
            raise exceptions.PermissionDenied("You do not have permission to update activities.")

        act = self.get_object()
        try:
            updated = update_activity(act.id, request.data, user=request.user)
            return Response(ActivityListSerializer(updated).data, status=status.HTTP_200_OK)
        except BusinessRuleViolation as e:
            return Response({"detail": str(e)}, status=status.HTTP_400_BAD_REQUEST)

    def destroy(self, request, *args, **kwargs):
        if not can(request.user, "crm:write"):
            raise exceptions.PermissionDenied("You do not have permission to delete activities.")

        act = self.get_object()
        delete_activity(act.id, user=request.user)
        return Response(status=status.HTTP_204_NO_CONTENT)

    @action(detail=True, methods=["post"], url_path="toggle-status")
    def toggle_status(self, request, pk=None):
        if not can(request.user, "crm:write"):
            raise exceptions.PermissionDenied("You do not have permission to update activities.")

        act = self.get_object()
        new_status = ActivityStatus.OPEN if act.status == ActivityStatus.DONE else ActivityStatus.DONE
        updated = update_activity(act.id, {"status": new_status}, user=request.user)
        return Response(ActivityListSerializer(updated).data, status=status.HTTP_200_OK)


class Customer360View(APIView):
    """
    Read-only, permission-scoped Customer 360 overview.
    """

    permission_classes = [permissions.IsAuthenticated]

    def get(self, request, customer_id):
        ensure_crm_enabled()
        try:
            data = get_customer_360_data(customer_id, request.user)
            return Response(data, status=status.HTTP_200_OK)
        except NotFoundError as e:
            return Response({"detail": str(e)}, status=status.HTTP_404_NOT_FOUND)


class CRMOverviewView(APIView):
    """
    Summary KPIs and small dashboard cards for commercial operations.
    """

    permission_classes = [permissions.IsAuthenticated]

    def get(self, request):
        ensure_crm_enabled()
        if not can(request.user, "crm:read"):
            raise exceptions.PermissionDenied("You do not have permission to access CRM.")

        user = request.user
        now = timezone.now()
        thirty_days_ago = now - timedelta(days=30)

        lead_qs = Lead.objects.all()
        act_qs = Activity.objects.all()

        user_company = get_user_company(user)
        if user_company:
            lead_qs = lead_qs.filter(company=user_company)
            act_qs = act_qs.filter(Q(company=user_company) | Q(lead__company=user_company))
        else:
            lead_qs = lead_qs.none()
            act_qs = act_qs.none()

        if not can(user, "crm:manage_all"):
            lead_qs = lead_qs.filter(owner=user)
            act_qs = act_qs.filter(Q(assigned_to=user) | Q(lead__owner=user))

        total_leads = lead_qs.count()
        new_leads_30d = lead_qs.filter(created_at__gte=thirty_days_ago).count()
        hot_leads = lead_qs.filter(temperature="Hot", stage__in=[
            LeadStage.NEW, LeadStage.CONTACTED, LeadStage.REQUIREMENT_GATHERED,
            LeadStage.QUOTATION_SENT, LeadStage.NEGOTIATION
        ]).count()
        won_leads_30d = lead_qs.filter(stage=LeadStage.WON, converted_at__gte=thirty_days_ago).count()

        open_stages = [
            LeadStage.NEW.value,
            LeadStage.CONTACTED.value,
            LeadStage.REQUIREMENT_GATHERED.value,
            LeadStage.QUOTATION_SENT.value,
            LeadStage.NEGOTIATION.value,
        ]
        open_leads = lead_qs.filter(stage__in=open_stages)
        pipeline_value = open_leads.aggregate(v=Sum("est_monthly_value"))["v"] or Decimal("0.00")

        total_resolved = lead_qs.filter(stage__in=[LeadStage.WON.value, LeadStage.LOST.value]).count()
        won_total = lead_qs.filter(stage=LeadStage.WON.value).count()
        conversion_rate = round((won_total / total_resolved * 100), 1) if total_resolved > 0 else None

        pending_followups = act_qs.filter(status="open").count()
        overdue_followups = act_qs.filter(status="open", due_at__lt=now).count()

        # By stage distribution
        by_stage = []
        for s in LeadStage:
            s_leads = lead_qs.filter(stage=s.value)
            s_val = s_leads.aggregate(v=Sum("est_monthly_value"))["v"] or Decimal("0.00")
            by_stage.append({
                "stage": s.value,
                "count": s_leads.count(),
                "total_monthly_value": str(s_val),
            })

        recent_leads = LeadListSerializer(lead_qs.order_by("-created_at")[:5], many=True).data

        data = {
            "total_leads": total_leads,
            "new_leads_30d": new_leads_30d,
            "hot_leads": hot_leads,
            "won_leads_30d": won_leads_30d,
            "pipeline_value": str(pipeline_value),
            "pipeline_value_aed": str(pipeline_value),
            "conversion_rate": conversion_rate,
            "conversion_rate_pct": conversion_rate,
            "pending_followups": pending_followups,
            "overdue_followups": overdue_followups,
            "by_stage": by_stage,
            "recent_leads": recent_leads,
        }
        return Response(data, status=status.HTTP_200_OK)


class CRMConfigView(APIView):
    """
    Public/authenticated read-only endpoint exposing CRM feature status.
    """

    permission_classes = [permissions.AllowAny]

    def get(self, request):
        return Response({
            "crm_enabled": is_crm_enabled(),
        }, status=status.HTTP_200_OK)


class CRMUsersView(APIView):
    """
    Returns active platform users for CRM Owner and Assigned-to selects.
    Requires crm:read.
    Loads active users of the user's company holding crm:read (Sales Executive,
    Sales Manager, Super Admin, or any role granted crm:*), excluding
    Workshop/Stores/Finance/Audit users.
    Includes a specific user ID (e.g. current owner) even if inactive or no longer qualifying.
    """

    permission_classes = [permissions.IsAuthenticated]

    def get(self, request):
        ensure_crm_enabled()
        if not can(request.user, "crm:read"):
            raise exceptions.PermissionDenied("You do not have permission to view CRM.")
        from apps.platform.models import User, UserRoleAssignment, RolePermission

        user_company = get_user_company(request.user)
        include_user_id = request.query_params.get("include_user_id") or request.query_params.get("current_owner")

        today = timezone.localdate()
        base_ura = UserRoleAssignment.objects.filter(
            Q(valid_to__isnull=True) | Q(valid_to__gte=today)
        )
        if user_company:
            base_ura = base_ura.filter(company=user_company)

        # Active role assignments holding crm:read via super_admin or roles with crm:* permissions
        crm_role_ids = RolePermission.objects.filter(
            Q(permission__code="crm:read") | Q(permission__code__startswith="crm:")
        ).values_list("role_id", flat=True)

        crm_ura = base_ura.filter(
            Q(role__code="super_admin") | Q(role_id__in=crm_role_ids)
        )
        crm_user_ids = set(crm_ura.values_list("user_id", flat=True))

        eligible_user_ids = crm_user_ids

        users_qs = User.objects.filter(id__in=eligible_user_ids, status="active")

        if include_user_id:
            try:
                inc_uid = uuid.UUID(str(include_user_id))
                extra_user = User.objects.filter(id=inc_uid)
                users_qs = (users_qs | extra_user).distinct()
            except (ValueError, TypeError):
                pass

        users = users_qs.order_by("full_name", "email").values("id", "email", "full_name")
        return Response(list(users), status=status.HTTP_200_OK)
