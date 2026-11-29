from django.urls import include, path
from rest_framework.routers import DefaultRouter
from apps.billing.api.views import CreditDebitNoteViewSet, InvoiceViewSet

router = DefaultRouter()
router.register(r"invoices", InvoiceViewSet, basename="invoice")
router.register(r"notes", CreditDebitNoteViewSet, basename="credit-debit-note")

urlpatterns = [
    path("", include(router.urls)),
]
