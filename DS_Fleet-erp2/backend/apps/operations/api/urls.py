from rest_framework.routers import DefaultRouter
from .views import (
    DispatchViewSet,
    JobViewSet,
    OperationExceptionViewSet,
    RRRLineViewSet,
    RRRViewSet,
    TripViewSet,
)

router = DefaultRouter()
router.register("rrrs", RRRViewSet, basename="rrr")
router.register("rrr-lines", RRRLineViewSet, basename="rrr-line")
router.register("jobs", JobViewSet, basename="job")
router.register("dispatches", DispatchViewSet, basename="dispatch")
router.register("trips", TripViewSet, basename="trip")
router.register("exceptions", OperationExceptionViewSet, basename="exception")

urlpatterns = router.urls
