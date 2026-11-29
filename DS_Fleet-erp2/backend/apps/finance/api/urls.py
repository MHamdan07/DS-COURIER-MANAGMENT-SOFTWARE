from django.urls import include, path
from rest_framework.routers import DefaultRouter
from .views import (
    APBalanceViewSet,
    ARBalanceViewSet,
    CustomerCreditPositionView,
    FinancialPostingLineViewSet,
    FinancialPostingViewSet,
    GLAccountViewSet,
    PostingRuleViewSet,
)

router = DefaultRouter()
router.register(r"gl-accounts", GLAccountViewSet, basename="gl-account")
router.register(r"posting-rules", PostingRuleViewSet, basename="posting-rule")
router.register(r"postings", FinancialPostingViewSet, basename="financial-posting")
router.register(r"posting-lines", FinancialPostingLineViewSet, basename="financial-posting-line")
router.register(r"ar-balances", ARBalanceViewSet, basename="ar-balance")
router.register(r"ap-balances", APBalanceViewSet, basename="ap-balance")

urlpatterns = [
    path("", include(router.urls)),
    path("customer-credit-position/<uuid:customer_id>/", CustomerCreditPositionView.as_view(), name="customer-credit-position"),
]
