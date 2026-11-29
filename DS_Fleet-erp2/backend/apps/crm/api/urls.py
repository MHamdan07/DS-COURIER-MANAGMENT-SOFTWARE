from django.urls import path, include
from rest_framework.routers import DefaultRouter

from apps.crm.api.views import (
    LeadViewSet,
    ActivityViewSet,
    Customer360View,
    CRMOverviewView,
    CRMConfigView,
    CRMUsersView,
)

router = DefaultRouter()
router.register(r"leads", LeadViewSet, basename="crm-leads")
router.register(r"activities", ActivityViewSet, basename="crm-activities")

urlpatterns = [
    path("config/", CRMConfigView.as_view(), name="crm-config"),
    path("users/", CRMUsersView.as_view(), name="crm-users"),
    path("overview/", CRMOverviewView.as_view(), name="crm-overview"),
    path("customers/<uuid:customer_id>/360/", Customer360View.as_view(), name="crm-customer-360"),
    path("customer-360/<uuid:customer_id>/", Customer360View.as_view(), name="crm-customer-360-alt"),
    path("", include(router.urls)),
]
