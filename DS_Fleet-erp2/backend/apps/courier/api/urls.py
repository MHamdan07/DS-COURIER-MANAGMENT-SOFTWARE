from django.urls import include, path
from rest_framework.routers import DefaultRouter
from .views import CourierAnalyticsView, ParcelViewSet, PublicTrackingView

router = DefaultRouter()
router.register(r"parcels", ParcelViewSet, basename="courier-parcel")

urlpatterns = [
    path("", include(router.urls)),
    path("track/<str:tracking_number>/", PublicTrackingView.as_view(), name="courier-public-track"),
    path("analytics/", CourierAnalyticsView.as_view(), name="courier-analytics"),
]
