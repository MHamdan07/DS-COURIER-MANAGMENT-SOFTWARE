from django.contrib import admin
from django.urls import include, path
from django.utils import timezone
from drf_spectacular.views import (
    SpectacularAPIView,
    SpectacularRedocView,
    SpectacularSwaggerView,
)
from drf_spectacular.utils import extend_schema, inline_serializer
from rest_framework import permissions, serializers, status
from rest_framework.response import Response
from rest_framework.views import APIView


@extend_schema(
    summary="Service Health Check",
    description="Returns API runtime health, database connectivity, and timestamp.",
    responses={
        200: inline_serializer(
            name="HealthCheckResponse",
            fields={
                "status": serializers.CharField(),
                "database": serializers.CharField(),
                "timestamp": serializers.DateTimeField(),
                "version": serializers.CharField(),
            },
        )
    },
)
class HealthCheckView(APIView):
    """
    Health check endpoint verifying API service status.
    """

    permission_classes = [permissions.AllowAny]

    def get(self, request):
        from django.db import connection

        db_ok = True
        try:
            with connection.cursor() as cursor:
                cursor.execute("SELECT 1;")
        except Exception:
            db_ok = False

        return Response(
            {
                "status": "healthy" if db_ok else "degraded",
                "database": "connected" if db_ok else "unreachable",
                "timestamp": timezone.now().isoformat(),
                "version": "2.0.0",
            },
            status=status.HTTP_200_OK if db_ok else status.HTTP_503_SERVICE_UNAVAILABLE,
        )


urlpatterns = [
    # Django Admin
    path("admin/", admin.site.urls),

    # OpenAPI Schema & Interactive Docs
    path("api/schema/", SpectacularAPIView.as_view(), name="schema"),
    path("api/docs/", SpectacularSwaggerView.as_view(url_name="schema"), name="swagger-ui"),
    path("api/redoc/", SpectacularRedocView.as_view(url_name="schema"), name="redoc"),

    # Health check
    path("api/v1/health/", HealthCheckView.as_view(), name="health-check"),

    # Platform Module API
    path("api/v1/platform/", include("apps.platform.api.urls")),

    # Master Data Module API
    path("api/v1/masterdata/", include("apps.masterdata.api.urls")),

    # Operations Module API
    path("api/v1/operations/", include("apps.operations.api.urls")),

    # Tracking Module API
    path("api/v1/tracking/", include("apps.tracking.api.urls")),
    path("tracking/", include("apps.tracking.api.urls")),

    # Maintenance Module API
    path("api/v1/maintenance/", include("apps.maintenance.api.urls")),

    # Costs Module API
    path("api/v1/costs/", include("apps.costs.api.urls")),

    # Billing Module API
    path("api/v1/billing/", include("apps.billing.api.urls")),

    # Finance Module API
    path("api/v1/finance/", include("apps.finance.api.urls")),

    # Analytics Module API
    path("api/v1/analytics/", include("apps.analytics.api.urls")),

    # CRM Module API
    path("api/v1/crm/", include("apps.crm.api.urls")),

    # Daily Digest Module API
    path("api/v1/digest/", include("apps.digest.api.urls")),

    # Courier Operations Module API
    path("api/v1/courier/", include("apps.courier.api.urls")),

    # Merchant Portal & E-Commerce APIs
    path("api/v1/merchant/", include("apps.merchants.api.urls")),

    # Hub Operations, Bagging & Inter-Branch Manifests API
    path("api/v1/hub/", include("apps.hub_ops.api.urls")),

    # Last-Mile Delivery Runsheets & Mobile Rider API
    path("api/v1/lastmile/", include("apps.lastmile.api.urls")),

    # COD Cash Settlement & Merchant Remittance API
    path("api/v1/cod/", include("apps.cod.api.urls")),

    # Integration Connectors API
    path("api/v1/integrations/", include("apps.tracking.integrations.urls")),
    path("api/v1/integrations/", include("apps.costs.integrations.urls")),
    path("api/v1/integrations/", include("apps.finance.integrations.urls")),
]
