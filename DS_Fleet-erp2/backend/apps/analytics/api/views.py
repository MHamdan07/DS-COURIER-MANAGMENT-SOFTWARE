import uuid
from drf_spectacular.utils import extend_schema, OpenApiParameter
from rest_framework import status, viewsets
from rest_framework.response import Response
from rest_framework.views import APIView

from core.exceptions import ApplicationError, BusinessRuleViolation, PermissionDeniedError
from core.scoping import get_user_scoped_branches, get_user_scoped_companies, scope_queryset
from apps.platform.models import Company, FinancialPeriod
from apps.analytics.models import (
    KPIDefinition,
    Target,
    TripMetrics,
    VehiclePeriodMetrics,
)
from apps.analytics.permissions import (
    AnalyticsConfigurePermission,
    AnalyticsExecutivePermission,
    AnalyticsReadPermission,
    TargetPermission,
)
from apps.analytics.services import (
    compare_entities,
    compare_periods,
    get_actual_vs_target,
    get_executive_dashboard,
    get_kpi_summary,
    get_vehicle_pnl,
    refresh_analytics,
)
from .serializers import (
    ActualVsTargetRowSerializer,
    CompareEntitiesRowSerializer,
    ComparePeriodsResponseSerializer,
    ExecutiveDashboardSerializer,
    KPIDefinitionSerializer,
    KPISummarySerializer,
    RefreshAnalyticsRequestSerializer,
    TargetSerializer,
    TripMetricsSerializer,
    VehiclePeriodMetricsSerializer,
    VehiclePnLRowSerializer,
)


def _get_request_company(request):
    comp_param = request.query_params.get("company_id") or (
        request.data.get("company_id") if isinstance(request.data, dict) else None
    )
    scoped = get_user_scoped_companies(request.user)

    if comp_param:
        comp_uuid = uuid.UUID(str(comp_param))
        if scoped is not None and comp_uuid not in scoped:
            raise PermissionDeniedError(f"Access denied: not authorized for company {comp_param}")
        comp = Company.objects.filter(id=comp_uuid).first()
        if not comp:
            raise BusinessRuleViolation(f"Company {comp_param} does not exist.")
        return comp

    if scoped:
        return Company.objects.filter(id=scoped[0]).first()

    if scoped is None or getattr(request.user, "is_superuser", False):
        comp = Company.objects.first()
        if comp:
            return comp

    raise PermissionDeniedError("No company accessible to user.")


class KPIDefinitionViewSet(viewsets.ReadOnlyModelViewSet):
    """
    Global KPI definitions lookup.
    """
    queryset = KPIDefinition.objects.all().order_by("code")
    serializer_class = KPIDefinitionSerializer
    permission_classes = [AnalyticsReadPermission]
    filterset_fields = ["code", "unit"]
    search_fields = ["code", "name", "description"]


class TargetViewSet(viewsets.ModelViewSet):
    """
    CRUD management of performance targets.
    Read -> analytics:read
    Write -> analytics:configure
    """
    serializer_class = TargetSerializer
    permission_classes = [TargetPermission]
    http_method_names = ["get", "post", "put", "patch", "delete", "head", "options"]

    def get_queryset(self):
        qs = (
            Target.objects.all()
            .select_related("company", "kpi_definition", "financial_period")
            .order_by("-created_at")
        )
        qs = scope_queryset(qs, self.request.user)

        period_id = self.request.query_params.get("financial_period_id")
        if period_id:
            qs = qs.filter(financial_period_id=period_id)

        kpi_code = self.request.query_params.get("kpi_code")
        if kpi_code:
            qs = qs.filter(kpi_definition__code=kpi_code)

        scope_type = self.request.query_params.get("scope_type")
        if scope_type:
            qs = qs.filter(scope_type=scope_type)

        return qs

    def perform_create(self, serializer):
        user_id = getattr(self.request.user, "id", None)
        serializer.save(created_by=user_id, updated_by=user_id)

    def perform_update(self, serializer):
        user_id = getattr(self.request.user, "id", None)
        serializer.save(updated_by=user_id)


class VehiclePeriodMetricsViewSet(viewsets.ReadOnlyModelViewSet):
    """
    Read-only viewset for vehicle period metrics.
    """
    serializer_class = VehiclePeriodMetricsSerializer
    permission_classes = [AnalyticsReadPermission]

    def get_queryset(self):
        qs = (
            VehiclePeriodMetrics.objects.all()
            .select_related("company", "vehicle", "financial_period")
            .order_by("vehicle__unit_no")
        )
        qs = scope_queryset(qs, self.request.user, branch_field="vehicle__home_branch_id")

        period_id = self.request.query_params.get("financial_period_id")
        if period_id:
            qs = qs.filter(financial_period_id=period_id)

        vehicle_id = self.request.query_params.get("vehicle_id")
        if vehicle_id:
            qs = qs.filter(vehicle_id=vehicle_id)

        branch_id = self.request.query_params.get("branch_id")
        if branch_id:
            qs = qs.filter(vehicle__home_branch_id=branch_id)

        return qs


class TripMetricsViewSet(viewsets.ReadOnlyModelViewSet):
    """
    Read-only viewset for trip metrics.
    """
    serializer_class = TripMetricsSerializer
    permission_classes = [AnalyticsReadPermission]

    def get_queryset(self):
        qs = (
            TripMetrics.objects.all()
            .select_related("trip", "trip__vehicle", "trip__company")
            .order_by("-refreshed_at")
        )
        qs = scope_queryset(qs, self.request.user, company_field="trip__company_id", branch_field="trip__branch_id")

        trip_id = self.request.query_params.get("trip_id")
        if trip_id:
            qs = qs.filter(trip_id=trip_id)

        period_id = self.request.query_params.get("financial_period_id")
        if period_id:
            fp = FinancialPeriod.objects.filter(id=period_id).first()
            if fp:
                qs = qs.filter(
                    trip__end_at__isnull=False,
                    trip__end_at__date__gte=fp.start_date,
                    trip__end_at__date__lte=fp.end_date,
                )

        return qs


class RefreshAnalyticsView(APIView):
    """
    Triggers refresh of vehicle period metrics and trip metrics.
    Requires analytics:configure permission.
    """
    permission_classes = [AnalyticsConfigurePermission]

    @extend_schema(
        request=RefreshAnalyticsRequestSerializer,
        responses={200: dict},
    )
    def post(self, request):
        serializer = RefreshAnalyticsRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        company = _get_request_company(request)
        period_id = serializer.validated_data["financial_period_id"]
        period = FinancialPeriod.objects.filter(id=period_id).first()
        if not period:
            raise BusinessRuleViolation(f"Financial period {period_id} does not exist.")

        result = refresh_analytics(company, period)
        return Response(
            {
                "status": "success",
                "company_id": company.id,
                "financial_period_id": period.id,
                "data": result,
            },
            status=status.HTTP_200_OK,
        )


class VehiclePnLView(APIView):
    """
    Returns vehicle P&L analysis for vehicles in a financial period.
    """
    permission_classes = [AnalyticsReadPermission]

    @extend_schema(
        parameters=[
            OpenApiParameter("financial_period_id", type=uuid.UUID, required=True),
            OpenApiParameter("vehicle_id", type=uuid.UUID, required=False),
            OpenApiParameter("branch_id", type=uuid.UUID, required=False),
        ],
        responses={200: VehiclePnLRowSerializer(many=True)},
    )
    def get(self, request):
        company = _get_request_company(request)
        period_id = request.query_params.get("financial_period_id")
        if not period_id:
            raise BusinessRuleViolation("financial_period_id is required.")

        period = FinancialPeriod.objects.filter(id=period_id).first()
        if not period:
            raise BusinessRuleViolation(f"Financial period {period_id} not found.")

        vehicle_id = request.query_params.get("vehicle_id")
        branch_id = request.query_params.get("branch_id")

        # Verify branch scoping
        scoped_branches = get_user_scoped_branches(request.user, company_id=company.id)
        if branch_id and scoped_branches is not None:
            if uuid.UUID(str(branch_id)) not in scoped_branches:
                raise PermissionDeniedError(f"Access denied for branch {branch_id}")

        data = get_vehicle_pnl(company, period, vehicle=vehicle_id, branch=branch_id)
        serializer = VehiclePnLRowSerializer(data, many=True)
        return Response(serializer.data, status=status.HTTP_200_OK)


class KPISummaryView(APIView):
    """
    Returns aggregated KPI summary for company or branch in a financial period.
    """
    permission_classes = [AnalyticsReadPermission]

    @extend_schema(
        parameters=[
            OpenApiParameter("financial_period_id", type=uuid.UUID, required=True),
            OpenApiParameter("branch_id", type=uuid.UUID, required=False),
        ],
        responses={200: KPISummarySerializer},
    )
    def get(self, request):
        company = _get_request_company(request)
        period_id = request.query_params.get("financial_period_id")
        if not period_id:
            raise BusinessRuleViolation("financial_period_id is required.")

        period = FinancialPeriod.objects.filter(id=period_id).first()
        if not period:
            raise BusinessRuleViolation(f"Financial period {period_id} not found.")

        branch_id = request.query_params.get("branch_id")
        scoped_branches = get_user_scoped_branches(request.user, company_id=company.id)
        if branch_id and scoped_branches is not None:
            if uuid.UUID(str(branch_id)) not in scoped_branches:
                raise PermissionDeniedError(f"Access denied for branch {branch_id}")

        data = get_kpi_summary(company, period, branch=branch_id)
        serializer = KPISummarySerializer(data)
        return Response(serializer.data, status=status.HTTP_200_OK)


class ComparePeriodsView(APIView):
    """
    Compares a KPI across two financial periods.
    """
    permission_classes = [AnalyticsReadPermission]

    @extend_schema(
        parameters=[
            OpenApiParameter("kpi_code", type=str, required=True),
            OpenApiParameter("period_a_id", type=uuid.UUID, required=True),
            OpenApiParameter("period_b_id", type=uuid.UUID, required=True),
            OpenApiParameter("scope_type", type=str, default="company"),
            OpenApiParameter("scope_id", type=uuid.UUID, required=False),
        ],
        responses={200: ComparePeriodsResponseSerializer},
    )
    def get(self, request):
        company = _get_request_company(request)
        kpi_code = request.query_params.get("kpi_code")
        period_a_id = request.query_params.get("period_a_id")
        period_b_id = request.query_params.get("period_b_id")

        if not kpi_code or not period_a_id or not period_b_id:
            raise BusinessRuleViolation("kpi_code, period_a_id, and period_b_id are required.")

        scope_type = request.query_params.get("scope_type", "company")
        scope_id = request.query_params.get("scope_id")

        data = compare_periods(
            company=company,
            kpi_code=kpi_code,
            period_a=period_a_id,
            period_b=period_b_id,
            scope_type=scope_type,
            scope_id=scope_id,
        )
        serializer = ComparePeriodsResponseSerializer(data)
        return Response(serializer.data, status=status.HTTP_200_OK)


class CompareEntitiesView(APIView):
    """
    Ranks entities (vehicle, route, driver, customer) by a KPI.
    """
    permission_classes = [AnalyticsReadPermission]

    @extend_schema(
        parameters=[
            OpenApiParameter("financial_period_id", type=uuid.UUID, required=True),
            OpenApiParameter("entity_type", type=str, required=True),
            OpenApiParameter("kpi_code", type=str, required=True),
        ],
        responses={200: CompareEntitiesRowSerializer(many=True)},
    )
    def get(self, request):
        company = _get_request_company(request)
        period_id = request.query_params.get("financial_period_id")
        entity_type = request.query_params.get("entity_type")
        kpi_code = request.query_params.get("kpi_code")

        if not period_id or not entity_type or not kpi_code:
            raise BusinessRuleViolation("financial_period_id, entity_type, and kpi_code are required.")

        data = compare_entities(
            company=company,
            period=period_id,
            entity_type=entity_type,
            kpi_code=kpi_code,
        )
        serializer = CompareEntitiesRowSerializer(data, many=True)
        return Response(serializer.data, status=status.HTTP_200_OK)


class ActualVsTargetView(APIView):
    """
    Compares realized actuals against targets for a period.
    """
    permission_classes = [AnalyticsReadPermission]

    @extend_schema(
        parameters=[
            OpenApiParameter("financial_period_id", type=uuid.UUID, required=True),
            OpenApiParameter("kpi_code", type=str, required=False),
        ],
        responses={200: ActualVsTargetRowSerializer(many=True)},
    )
    def get(self, request):
        company = _get_request_company(request)
        period_id = request.query_params.get("financial_period_id")
        if not period_id:
            raise BusinessRuleViolation("financial_period_id is required.")

        kpi_code = request.query_params.get("kpi_code")

        data = get_actual_vs_target(
            company=company,
            period=period_id,
            kpi_code=kpi_code,
        )
        serializer = ActualVsTargetRowSerializer(data, many=True)
        return Response(serializer.data, status=status.HTTP_200_OK)


class ExecutiveDashboardView(APIView):
    """
    Executive dashboard overview.
    Requires analytics:read permission.
    """
    permission_classes = [AnalyticsExecutivePermission]

    @extend_schema(
        parameters=[
            OpenApiParameter("financial_period_id", type=uuid.UUID, required=True),
        ],
        responses={200: ExecutiveDashboardSerializer},
    )
    def get(self, request):
        company = _get_request_company(request)
        period_id = request.query_params.get("financial_period_id")
        if not period_id:
            raise BusinessRuleViolation("financial_period_id is required.")

        data = get_executive_dashboard(
            company=company,
            period=period_id,
        )
        serializer = ExecutiveDashboardSerializer(data)
        return Response(serializer.data, status=status.HTTP_200_OK)
