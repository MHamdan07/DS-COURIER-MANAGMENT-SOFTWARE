from django.urls import include, path
from rest_framework.routers import DefaultRouter
from .views import (
    CashierPendingRunsheetsView,
    CashierSettleRunsheetView,
    MerchantPayoutViewSet,
)

router = DefaultRouter()
router.register(r"payouts", MerchantPayoutViewSet, basename="cod-payout")

urlpatterns = [
    path("", include(router.urls)),
    path("cashier/pending-runsheets/", CashierPendingRunsheetsView.as_view(), name="cod-cashier-pending"),
    path("cashier/settle/", CashierSettleRunsheetView.as_view(), name="cod-cashier-settle"),
]
