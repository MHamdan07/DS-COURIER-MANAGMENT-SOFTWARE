from django.urls import include, path
from rest_framework.routers import DefaultRouter
from .views import BagViewSet, InboundLooseScanView, ManifestViewSet

router = DefaultRouter()
router.register(r"bags", BagViewSet, basename="courier-bag")
router.register(r"manifests", ManifestViewSet, basename="courier-manifest")

urlpatterns = [
    path("", include(router.urls)),
    path("inbound-scan/", InboundLooseScanView.as_view(), name="inbound-scan"),
]
