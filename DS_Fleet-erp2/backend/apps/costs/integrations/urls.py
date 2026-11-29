from django.urls import path
from .views import FuelReadingsIngestView

urlpatterns = [
    path("fuel/readings", FuelReadingsIngestView.as_view(), name="integration-fuel-readings"),
    path("fuel/readings/", FuelReadingsIngestView.as_view(), name="integration-fuel-readings-slash"),
]
