from __future__ import annotations

from django.urls import include, path
from rest_framework.routers import DefaultRouter

from apps.inventory.views import (
    AssetViewSet,
    DepartmentViewSet,
    InventoryTreeView,
    NodeDetailView,
    PlantUnitViewSet,
    ProductionLineViewSet,
)

router = DefaultRouter()
router.register("plant-units", PlantUnitViewSet, basename="plant-unit")
router.register("departments", DepartmentViewSet, basename="department")
router.register("lines", ProductionLineViewSet, basename="production-line")
router.register("assets", AssetViewSet, basename="asset")

urlpatterns = [
    path("tree/", InventoryTreeView.as_view(), name="inventory-tree"),
    path("nodes/<str:kind>/<str:pk>/", NodeDetailView.as_view(), name="inventory-node-detail"),
    path("", include(router.urls)),
]
