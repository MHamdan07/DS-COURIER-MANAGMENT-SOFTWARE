from rest_framework.routers import DefaultRouter
from .views import (
    CityViewSet,
    ContractViewSet,
    CustomerContactViewSet,
    CustomerViewSet,
    DocumentTypeViewSet,
    DocumentViewSet,
    DriverAssignmentViewSet,
    DriverLicenseViewSet,
    DriverViewSet,
    IncidentViewSet,
    LocationViewSet,
    RateCardLineViewSet,
    RateCardViewSet,
    RouteViewSet,
    TrackerDeviceViewSet,
    VehicleAttachmentViewSet,
    VehicleTypeViewSet,
    VehicleViewSet,
    VendorViewSet,
)

router = DefaultRouter()
router.register("vehicle-types", VehicleTypeViewSet, basename="vehicle-type")
router.register("cities", CityViewSet, basename="city")
router.register("document-types", DocumentTypeViewSet, basename="document-type")
router.register("vendors", VendorViewSet, basename="vendor")
router.register("tracker-devices", TrackerDeviceViewSet, basename="tracker-device")
router.register("vehicles", VehicleViewSet, basename="vehicle")
router.register("vehicle-attachments", VehicleAttachmentViewSet, basename="vehicle-attachment")
router.register("drivers", DriverViewSet, basename="driver")
router.register("driver-licenses", DriverLicenseViewSet, basename="driver-license")
router.register("driver-assignments", DriverAssignmentViewSet, basename="driver-assignment")
router.register("customers", CustomerViewSet, basename="customer")
router.register("customer-contacts", CustomerContactViewSet, basename="customer-contact")
router.register("locations", LocationViewSet, basename="location")
router.register("routes", RouteViewSet, basename="route")
router.register("contracts", ContractViewSet, basename="contract")
router.register("rate-cards", RateCardViewSet, basename="rate-card")
router.register("rate-card-lines", RateCardLineViewSet, basename="rate-card-line")
router.register("documents", DocumentViewSet, basename="document")
router.register("incidents", IncidentViewSet, basename="incident")

urlpatterns = router.urls
