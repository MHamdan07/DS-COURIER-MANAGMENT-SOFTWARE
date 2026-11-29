import datetime
import uuid
from zoneinfo import ZoneInfo
from django.core.exceptions import ValidationError
from django.db import models
from django.utils import timezone
from rest_framework import permissions, status
from rest_framework.exceptions import PermissionDenied
from rest_framework.response import Response
from rest_framework.views import APIView
from core.permissions import can, is_super_admin_user
from core.scoping import get_user_scoped_branches, get_user_scoped_companies
from apps.masterdata.models import Vehicle
from apps.operations.models import ExceptionStatus, ExceptionType, OperationException
from apps.platform.models import Company, Role, UserRoleAssignment
from apps.digest.models import DailyDigest, DigestSettings
from apps.digest.services import batch_resolve_source_documents, resolve_exception_ref_and_label
from .serializers import (
    DailyDigestDetailSerializer,
    DailyDigestSerializer,
    DigestSettingsSerializer,
)


def get_user_company_and_branches(request):
    """
    Resolves the user's active company and branch scope:
    - company: Company instance or None
    - branch_ids: None (unrestricted/all branches) or list of branch UUIDs
    Raises PermissionDenied if the user is unauthenticated or has no company scope.
    """
    user = request.user
    if not user or not user.is_authenticated:
        raise PermissionDenied("Authentication credentials were not provided.")

    scoped_companies = get_user_scoped_companies(user)

    company_id_param = request.query_params.get("company_id") or (
        request.data.get("company_id") if isinstance(request.data, dict) else None
    )

    company = None
    if company_id_param:
        try:
            comp_uuid = uuid.UUID(str(company_id_param))
            if scoped_companies is not None and comp_uuid not in scoped_companies:
                raise PermissionDenied(f"Access denied: not authorized for company {company_id_param}")
            company = Company.objects.filter(id=comp_uuid).first()
        except (ValueError, TypeError):
            raise PermissionDenied("Invalid company ID.")

    if not company:
        today = timezone.localdate()
        assigned_comp_id = (
            UserRoleAssignment.objects.filter(user=user, valid_from__lte=today)
            .filter(models.Q(valid_to__isnull=True) | models.Q(valid_to__gte=today))
            .values_list("company_id", flat=True)
            .first()
        )
        if assigned_comp_id:
            company = Company.objects.filter(id=assigned_comp_id).first()
        elif scoped_companies:
            company = Company.objects.filter(id=scoped_companies[0]).first()
        elif scoped_companies is None or getattr(user, "is_superuser", False):
            company = Company.objects.first()

    if not company:
        raise PermissionDenied("No company accessible to user.")

    branch_ids = get_user_scoped_branches(user, company_id=company.id)
    return company, branch_ids


def is_settings_admin_user(user, company=None) -> bool:
    """
    Checks if user has administrative rights to digest settings:
    - superuser / super_admin role
    - platform:write permission
    - company-scoped super_admin or admin role
    """
    if not user or not user.is_authenticated:
        return False
    if getattr(user, "is_superuser", False):
        return True
    if is_super_admin_user(user):
        return True
    if can(user, "platform:write"):
        return True

    try:
        today = timezone.localdate()
        qs = UserRoleAssignment.objects.filter(
            user=user,
            valid_from__lte=today,
            role__code__in=["super_admin", "admin", "settings_admin"],
        ).filter(
            models.Q(valid_to__isnull=True) | models.Q(valid_to__gte=today)
        )
        if company:
            qs = qs.filter(company=company)
        return qs.exists()
    except Exception:
        return False


def _resolve_branch(company, branch_param):
    if not branch_param:
        return None
    try:
        b_uuid = uuid.UUID(str(branch_param))
        return company.branches.filter(id=b_uuid).first()
    except (ValueError, TypeError):
        return company.branches.filter(code=str(branch_param)).first()


class DailyDigestListView(APIView):
    """
    GET /api/v1/digest/
    Returns list of digests scoped to user's company and branch access.
    Query params: date (YYYY-MM-DD, defaults to yesterday), branch (code or UUID).
    """

    permission_classes = [permissions.IsAuthenticated]

    def get(self, request):
        company, branch_ids = get_user_company_and_branches(request)
        is_admin = is_settings_admin_user(request.user, company)

        date_str = request.query_params.get("date")
        if date_str:
            try:
                target_date = datetime.date.fromisoformat(date_str)
            except ValueError:
                return Response(
                    {"detail": "Invalid date format. Expected YYYY-MM-DD."},
                    status=status.HTTP_400_BAD_REQUEST,
                )
        else:
            settings_obj = DigestSettings.objects.filter(company=company).first()
            tz_name = settings_obj.timezone if settings_obj and settings_obj.timezone else "Asia/Karachi"
            try:
                tz = ZoneInfo(tz_name)
            except Exception:
                tz = ZoneInfo("Asia/Karachi")
            target_date = timezone.now().astimezone(tz).date() - datetime.timedelta(days=1)

        branch_param = request.query_params.get("branch")
        qs = DailyDigest.objects.filter(company=company, digest_date=target_date)

        if branch_ids is None:
            # All-branches scope: can see all branch digests + company-wide
            if branch_param:
                branch = _resolve_branch(company, branch_param)
                if not branch:
                    return Response([], status=status.HTTP_200_OK)
                qs = qs.filter(branch=branch)
        else:
            # Branch-restricted scope: never see company-wide (branch is None)
            qs = qs.filter(branch_id__in=branch_ids)
            if branch_param:
                branch = _resolve_branch(company, branch_param)
                if not branch or branch.id not in branch_ids:
                    return Response([], status=status.HTTP_200_OK)
                qs = qs.filter(branch=branch)

        qs = qs.select_related("branch").order_by("branch__name")
        serializer = DailyDigestSerializer(qs, many=True, context={"is_admin": is_admin})
        return Response(serializer.data, status=status.HTTP_200_OK)


class DailyDigestDetailView(APIView):
    """
    GET /api/v1/digest/<uuid:id>/
    Returns single digest detail with real-time LIVE status of each exception.
    """

    permission_classes = [permissions.IsAuthenticated]

    def get(self, request, id):
        company, branch_ids = get_user_company_and_branches(request)
        is_admin = is_settings_admin_user(request.user, company)

        digest = DailyDigest.objects.filter(id=id).select_related("company", "branch").first()
        if not digest:
            return Response({"detail": "Not found."}, status=status.HTTP_404_NOT_FOUND)

        # Cross-company security check
        if digest.company_id != company.id:
            return Response({"detail": "Not found."}, status=status.HTTP_404_NOT_FOUND)

        # Branch scoping security check
        if digest.branch is None:
            if branch_ids is not None:
                # Branch users cannot see company-wide digests
                return Response({"detail": "Not found."}, status=status.HTTP_404_NOT_FOUND)
        else:
            if branch_ids is not None and digest.branch_id not in branch_ids:
                return Response({"detail": "Not found."}, status=status.HTTP_404_NOT_FOUND)

        # Compute LIVE status and links for all exception IDs in facts items
        facts = digest.facts or {}
        raw_ids = []

        # 1. old_pending items
        for item in facts.get("old_pending", {}).get("items", []):
            if isinstance(item, dict) and item.get("exception_id"):
                raw_ids.append(item["exception_id"])

        # 2. open_by_type items
        for type_data in facts.get("open_by_type", {}).values():
            if isinstance(type_data, dict):
                for item in type_data.get("items", []):
                    if isinstance(item, dict) and item.get("exception_id"):
                        raw_ids.append(item["exception_id"])

        # 3. resolved items
        for item in facts.get("resolved", {}).get("items", []):
            if isinstance(item, dict) and item.get("exception_id"):
                raw_ids.append(item["exception_id"])

        valid_uuids = []
        for rid in raw_ids:
            try:
                valid_uuids.append(uuid.UUID(str(rid)))
            except (ValueError, TypeError):
                pass

        # One query, read-only: live status + source record links (scoped to company)
        existing_status = {}
        links = {}
        if valid_uuids:
            exc_rows = list(
                OperationException.objects.filter(
                    id__in=valid_uuids, company_id=company.id
                ).values(
                    "id",
                    "status",
                    "source_entity_type",
                    "source_entity_id",
                    "job_id",
                    "job__job_no",
                    "trip_id",
                    "trip__trip_no",
                    "vehicle_id",
                    "vehicle__unit_no",
                    "vehicle__registration_no",
                )
            )

            source_refs = [
                (exc["source_entity_type"], exc["source_entity_id"])
                for exc in exc_rows
                if exc.get("source_entity_type") and exc.get("source_entity_id")
            ]
            source_doc_map = batch_resolve_source_documents(source_refs, company=company)

            for exc in exc_rows:
                eid_str = str(exc["id"])
                existing_status[eid_str] = (
                    "resolved" if exc["status"] == ExceptionStatus.RESOLVED else "open"
                )
                display_ref, source_label = resolve_exception_ref_and_label(
                    exc, source_doc_map
                )
                links[eid_str] = {
                    "exception_id": eid_str,
                    "source_type": exc["source_entity_type"] or None,
                    "source_id": str(exc["source_entity_id"]) if exc["source_entity_id"] else None,
                    "job_id": str(exc["job_id"]) if exc["job_id"] else None,
                    "trip_id": str(exc["trip_id"]) if exc["trip_id"] else None,
                    "vehicle_id": str(exc["vehicle_id"]) if exc["vehicle_id"] else None,
                    "display_ref": display_ref,
                    "source_label": source_label,
                }

        live_status = {}
        for rid in raw_ids:
            s_id = str(rid)
            live_status[s_id] = existing_status.get(s_id, "missing")

        serializer = DailyDigestDetailSerializer(digest, context={"is_admin": is_admin})
        data = serializer.data
        data["live_status"] = live_status
        data["links"] = links

        # Enrich top_vehicles with vehicle_id via single lookup query if present
        if "facts" in data and isinstance(data["facts"], dict):
            raw_top = data["facts"].get("top_vehicles")
            if isinstance(raw_top, list) and raw_top:
                top_vehicles = [dict(v) for v in raw_top if isinstance(v, dict)]
                codes = [
                    v["vehicle_code"]
                    for v in top_vehicles
                    if v.get("vehicle_code")
                ]
                existing_vids = []
                for v in top_vehicles:
                    if v.get("vehicle_id"):
                        try:
                            existing_vids.append(uuid.UUID(str(v["vehicle_id"])))
                        except (ValueError, TypeError):
                            pass

                v_map = {}
                company_vids = set()
                q_filter = models.Q()
                if codes:
                    q_filter |= models.Q(unit_no__in=codes) | models.Q(registration_no__in=codes)
                if existing_vids:
                    q_filter |= models.Q(id__in=existing_vids)

                if q_filter:
                    for v_obj in Vehicle.objects.filter(company=company).filter(q_filter).values("id", "unit_no", "registration_no"):
                        v_id = str(v_obj["id"])
                        company_vids.add(v_id)
                        if v_obj.get("unit_no"):
                            v_map[v_obj["unit_no"]] = v_id
                        if v_obj.get("registration_no"):
                            v_map[v_obj["registration_no"]] = v_id

                for v in top_vehicles:
                    code = v.get("vehicle_code")
                    vid = str(v["vehicle_id"]) if v.get("vehicle_id") else None
                    if code and code in v_map:
                        v["vehicle_id"] = v_map[code]
                    elif vid and vid in company_vids:
                        v["vehicle_id"] = vid
                    else:
                        v["vehicle_id"] = None

                data["facts"]["top_vehicles"] = top_vehicles

        return Response(data, status=status.HTTP_200_OK)


class DailyDigestAvailableDatesView(APIView):
    """
    GET /api/v1/digest/dates/
    Returns list of digest_date strings (desc, max 90) the user can access.
    """

    permission_classes = [permissions.IsAuthenticated]

    def get(self, request):
        company, branch_ids = get_user_company_and_branches(request)

        branch_param = request.query_params.get("branch")
        qs = DailyDigest.objects.filter(company=company)

        if branch_ids is None:
            if branch_param:
                branch = _resolve_branch(company, branch_param)
                if not branch:
                    return Response([], status=status.HTTP_200_OK)
                qs = qs.filter(branch=branch)
        else:
            qs = qs.filter(branch_id__in=branch_ids)
            if branch_param:
                branch = _resolve_branch(company, branch_param)
                if not branch or branch.id not in branch_ids:
                    return Response([], status=status.HTTP_200_OK)
                qs = qs.filter(branch=branch)

        dates = list(
            qs.order_by("-digest_date")
            .values_list("digest_date", flat=True)
            .distinct()[:90]
        )
        return Response([d.isoformat() for d in dates], status=status.HTTP_200_OK)


class DigestSettingsView(APIView):
    """
    GET /api/v1/digest/settings/
    PATCH /api/v1/digest/settings/
    Restricted to settings-admin users of the company.
    """

    permission_classes = [permissions.IsAuthenticated]

    def _check_admin(self, request, company):
        if not is_settings_admin_user(request.user, company):
            raise PermissionDenied("You do not have permission to access digest settings.")

    def get(self, request):
        company, _ = get_user_company_and_branches(request)
        self._check_admin(request, company)

        settings_obj, _ = DigestSettings.objects.get_or_create(company=company)
        serializer = DigestSettingsSerializer(settings_obj)
        return Response(serializer.data, status=status.HTTP_200_OK)

    def patch(self, request):
        company, _ = get_user_company_and_branches(request)
        self._check_admin(request, company)

        settings_obj, _ = DigestSettings.objects.get_or_create(company=company)
        data = request.data

        if "enabled" in data:
            settings_obj.enabled = bool(data["enabled"])

        if "send_time" in data:
            raw_time = data["send_time"]
            if isinstance(raw_time, str):
                parts = raw_time.split(":")
                try:
                    hour = int(parts[0])
                    minute = int(parts[1])
                    second = int(parts[2]) if len(parts) > 2 else 0
                    settings_obj.send_time = datetime.time(hour, minute, second)
                except Exception:
                    return Response(
                        {"send_time": ["Invalid time format. Expected HH:MM."]},
                        status=status.HTTP_400_BAD_REQUEST,
                    )
            elif isinstance(raw_time, datetime.time):
                settings_obj.send_time = raw_time

        if "timezone" in data:
            settings_obj.timezone = str(data["timezone"])

        if "email_enabled" in data:
            settings_obj.email_enabled = bool(data["email_enabled"])

        if "recipient_roles" in data:
            settings_obj.recipient_roles = data["recipient_roles"]

        if "unavailable_feature_types" in data:
            settings_obj.unavailable_feature_types = data["unavailable_feature_types"]

        try:
            settings_obj.full_clean()
        except ValidationError as e:
            return Response(
                e.message_dict if hasattr(e, "message_dict") else {"detail": str(e)},
                status=status.HTTP_400_BAD_REQUEST,
            )

        settings_obj.save()
        serializer = DigestSettingsSerializer(settings_obj)
        return Response(serializer.data, status=status.HTTP_200_OK)


class DigestSettingsOptionsView(APIView):
    """
    GET /api/v1/digest/settings/options/
    Provides exception types and roles for dropdowns (settings-admin only).
    """

    permission_classes = [permissions.IsAuthenticated]

    def get(self, request):
        company, _ = get_user_company_and_branches(request)
        if not is_settings_admin_user(request.user, company):
            raise PermissionDenied("You do not have permission to access digest settings options.")

        options = {
            "exception_types": [
                {"value": choice[0], "label": choice[1]} for choice in ExceptionType.choices
            ],
            "roles": list(
                Role.objects.filter(status="active").order_by("name").values("code", "name")
            ),
        }
        return Response(options, status=status.HTTP_200_OK)
