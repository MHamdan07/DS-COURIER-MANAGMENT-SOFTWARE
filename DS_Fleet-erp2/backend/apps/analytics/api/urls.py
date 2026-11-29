from django.urls import include, path
from rest_framework.routers import DefaultRouter

from .views import (
    ActualVsTargetView,
    CompareEntitiesView,
    ComparePeriodsView,
    ExecutiveDashboardView,
    KPIDefinitionViewSet,
    KPISummaryView,
    RefreshAnalyticsView,
    TargetViewSet,
    TripMetricsViewSet,
    VehiclePeriodMetricsViewSet,
    VehiclePnLView,
)

router = DefaultRouter()
router.register(r"kpi-definitions", KPIDefinitionViewSet, basename="kpi-definitions")
router.register(r"targets", TargetViewSet, basename="targets")
router.register(r"vehicle-period-metrics", VehiclePeriodMetricsViewSet, basename="vehicle-period-metrics")
router.register(r"trip-metrics", TripMetricsViewSet, basename="trip-metrics")

urlpatterns = [
    # Custom Analytics Actions & Reports
    path("refresh/", RefreshAnalyticsView.as_view(), name="analytics-refresh"),
    path("vehicle-pnl/", VehiclePnLView.as_view(), name="analytics-vehicle-pnl"),
    path("kpi-summary/", KPISummaryView.as_view(), name="analytics-kpi-summary"),
    path("compare-periods/", ComparePeriodsView.as_view(), name="analytics-compare-periods"),
    path("compare-entities/", CompareEntitiesView.as_view(), name="analytics-compare-entities"),
    path("actual-vs-target/", ActualVsTargetView.as_view(), name="analytics-actual-vs-target"),
    path("executive-dashboard/", ExecutiveDashboardView.as_view(), name="analytics-executive-dashboard"),

    # ViewSet CRUD & List
    path("", include(router.urls)),
]
