from django.urls import include, path
from rest_framework.routers import DefaultRouter
from .views import RunsheetItemDeliverView, RunsheetItemNDRView, RunsheetViewSet

router = DefaultRouter()
router.register(r"runsheets", RunsheetViewSet, basename="delivery-runsheet")

urlpatterns = [
    path("", include(router.urls)),
    path("items/<str:item_id>/deliver/", RunsheetItemDeliverView.as_view(), name="runsheet-item-deliver"),
    path("items/<str:item_id>/ndr/", RunsheetItemNDRView.as_view(), name="runsheet-item-ndr"),
]
