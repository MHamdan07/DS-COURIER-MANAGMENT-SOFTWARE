from django.urls import path
from .views import TrackerTelemetryIngestView

urlpatterns = [
    path("tracker/telemetry", TrackerTelemetryIngestView.as_view(), name="integration-tracker-telemetry"),
    path("tracker/telemetry/", TrackerTelemetryIngestView.as_view(), name="integration-tracker-telemetry-slash"),
]
