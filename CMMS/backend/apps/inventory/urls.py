"""Rotas do inventário."""

from django.urls import path
from rest_framework.routers import DefaultRouter

from apps.inventory.views import (
    AssetViewSet,
    DepartmentViewSet,
    InventoryTreeView,
    NodeOrdersView,
    PlantUnitViewSet,
    ProductionLineViewSet,
)

router = DefaultRouter()
router.register("plant-units", PlantUnitViewSet, basename="plant-units")
router.register("departments", DepartmentViewSet, basename="departments")
router.register("lines", ProductionLineViewSet, basename="lines")
router.register("assets", AssetViewSet, basename="assets")

urlpatterns = [
    path("tree/", InventoryTreeView.as_view(), name="inventory-tree"),
    path("tree/<str:node_type>/<uuid:node_id>/orders/", NodeOrdersView.as_view(), name="node-orders"),
    *router.urls,
]
