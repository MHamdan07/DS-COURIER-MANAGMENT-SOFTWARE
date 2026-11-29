from django.urls import path
from .views import (
    DailyDigestAvailableDatesView,
    DailyDigestDetailView,
    DailyDigestListView,
    DigestSettingsOptionsView,
    DigestSettingsView,
)

urlpatterns = [
    path("", DailyDigestListView.as_view(), name="digest-list"),
    path("digests/", DailyDigestListView.as_view(), name="digest-list-alt"),
    path("dates/", DailyDigestAvailableDatesView.as_view(), name="digest-dates"),
    path("settings/", DigestSettingsView.as_view(), name="digest-settings"),
    path("settings/options/", DigestSettingsOptionsView.as_view(), name="digest-settings-options"),
    path("<uuid:id>/", DailyDigestDetailView.as_view(), name="digest-detail"),
    path("digests/<uuid:id>/", DailyDigestDetailView.as_view(), name="digest-detail-alt"),
]

