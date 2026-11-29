from django.urls import path
from .views import (
    OracleAPBalancesView,
    OracleARBalancesView,
    OracleFetchPendingView,
    OracleMarkResultView,
    OracleResetStuckView,
)

urlpatterns = [
    path("oracle/fetch-pending", OracleFetchPendingView.as_view(), name="integration-oracle-fetch-pending"),
    path("oracle/fetch-pending/", OracleFetchPendingView.as_view(), name="integration-oracle-fetch-pending-slash"),
    path("oracle/mark-result", OracleMarkResultView.as_view(), name="integration-oracle-mark-result"),
    path("oracle/mark-result/", OracleMarkResultView.as_view(), name="integration-oracle-mark-result-slash"),
    path("oracle/ar-balances", OracleARBalancesView.as_view(), name="integration-oracle-ar-balances"),
    path("oracle/ar-balances/", OracleARBalancesView.as_view(), name="integration-oracle-ar-balances-slash"),
    path("oracle/ap-balances", OracleAPBalancesView.as_view(), name="integration-oracle-ap-balances"),
    path("oracle/ap-balances/", OracleAPBalancesView.as_view(), name="integration-oracle-ap-balances-slash"),
    path("oracle/reset-stuck", OracleResetStuckView.as_view(), name="integration-oracle-reset-stuck"),
    path("oracle/reset-stuck/", OracleResetStuckView.as_view(), name="integration-oracle-reset-stuck-slash"),
]
