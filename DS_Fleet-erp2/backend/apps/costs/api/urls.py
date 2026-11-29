from django.urls import include, path
from rest_framework.routers import DefaultRouter
from apps.costs.api.views import (
    CostAllocationViewSet,
    DriverAdvanceViewSet,
    ExpenseCategoryViewSet,
    ExpensePolicyViewSet,
    ExpenseViewSet,
    FuelSensorReadingViewSet,
    FuelTransactionViewSet,
    IncentiveViewSet,
)

router = DefaultRouter()
router.register(r"fuel", FuelTransactionViewSet, basename="fuel-transaction")
router.register(r"fuel-sensor-readings", FuelSensorReadingViewSet, basename="fuel-sensor-reading")
router.register(r"expense-categories", ExpenseCategoryViewSet, basename="expense-category")
router.register(r"expense-policies", ExpensePolicyViewSet, basename="expense-policy")
router.register(r"advances", DriverAdvanceViewSet, basename="driver-advance")
router.register(r"expenses", ExpenseViewSet, basename="expense")
router.register(r"incentives", IncentiveViewSet, basename="incentive")
router.register(r"allocations", CostAllocationViewSet, basename="cost-allocation")

urlpatterns = [
    path("", include(router.urls)),
]
