from django.urls import path
from .views import (
    MerchantBulkUploadView,
    MerchantBulkLabelsView,
    MerchantWalletBalanceView,
    MerchantStoreSyncView,
    MerchantShipmentsListView,
    MerchantProfileView,
)

urlpatterns = [
    path("bulk-upload/", MerchantBulkUploadView.as_view(), name="merchant-bulk-upload"),
    path("labels/bulk/", MerchantBulkLabelsView.as_view(), name="merchant-bulk-labels"),
    path("wallet/balance/", MerchantWalletBalanceView.as_view(), name="merchant-wallet-balance"),
    path("orders/create/", MerchantStoreSyncView.as_view(), name="merchant-store-order-create"),
    path("orders/", MerchantShipmentsListView.as_view(), name="merchant-orders-list"),
    path("profile/", MerchantProfileView.as_view(), name="merchant-profile"),
]
