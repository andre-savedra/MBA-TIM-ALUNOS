"""API do inventário: CRUD, árvore, autocomplete e ordens por nó."""

from __future__ import annotations

from django.db.models import Count, Q
from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.parsers import FormParser, MultiPartParser
from rest_framework.permissions import SAFE_METHODS
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.permissions import CapabilityPermission
from apps.api_keys.permissions import HasApiScope
from apps.core.pagination import StandardPagination
from apps.inventory import services
from apps.inventory.models import Asset, Department, PlantUnit, ProductionLine
from apps.inventory.serializers import (
    AssetAutocompleteSerializer,
    AssetSerializer,
    DepartmentSerializer,
    LineAutocompleteSerializer,
    PlantUnitSerializer,
    ProductionLineSerializer,
)


class InventoryViewSet(viewsets.ModelViewSet):
    """Base com autorização por capacidade e escopo de chave de API."""

    permission_classes = [CapabilityPermission, HasApiScope]
    capability = "inventory.manage"
    safe_capability = "inventory.view"

    def get_required_scopes(self):
        if self.request.method in SAFE_METHODS:
            return ["inventory:read"]
        return ["inventory:write"]

    def perform_destroy(self, instance):
        services.delete_node(instance)


class PlantUnitViewSet(InventoryViewSet):
    serializer_class = PlantUnitSerializer
    queryset = PlantUnit.objects.all().order_by("name")

    def get_queryset(self):
        queryset = super().get_queryset()
        if search := self.request.query_params.get("search"):
            queryset = queryset.filter(Q(name__icontains=search) | Q(code__icontains=search))
        if (is_active := self.request.query_params.get("is_active")) in {"true", "false"}:
            queryset = queryset.filter(is_active=is_active == "true")
        return queryset.annotate(departments_count=Count("departments"))


class DepartmentViewSet(InventoryViewSet):
    serializer_class = DepartmentSerializer
    queryset = Department.objects.select_related("plant_unit").order_by("name")

    def get_queryset(self):
        queryset = super().get_queryset()
        if unit := self.request.query_params.get("plant_unit"):
            queryset = queryset.filter(plant_unit_id=unit)
        if search := self.request.query_params.get("search"):
            queryset = queryset.filter(Q(name__icontains=search) | Q(code__icontains=search))
        return queryset


class ProductionLineViewSet(InventoryViewSet):
    serializer_class = ProductionLineSerializer
    queryset = ProductionLine.objects.select_related(
        "department", "department__plant_unit"
    ).order_by("name")

    def get_queryset(self):
        queryset = super().get_queryset()
        if unit := self.request.query_params.get("plant_unit"):
            queryset = queryset.filter(department__plant_unit_id=unit)
        if department := self.request.query_params.get("department"):
            queryset = queryset.filter(department_id=department)
        if search := self.request.query_params.get("search"):
            queryset = queryset.filter(Q(name__icontains=search) | Q(code__icontains=search))
        return queryset

    @action(detail=False, methods=["get"], permission_classes=[CapabilityPermission])
    def autocomplete(self, request):
        term = (request.query_params.get("q") or "").strip()
        if len(term) < 3:
            return Response([])
        queryset = (
            ProductionLine.objects.select_related("department", "department__plant_unit")
            .filter(Q(name__icontains=term) | Q(code__icontains=term))
            .order_by("name")[:20]
        )
        return Response(LineAutocompleteSerializer(queryset, many=True).data)


class AssetViewSet(InventoryViewSet):
    serializer_class = AssetSerializer
    queryset = Asset.objects.select_related(
        "line", "line__department", "line__department__plant_unit", "parent"
    ).order_by("path")

    def get_queryset(self):
        queryset = super().get_queryset()
        params = self.request.query_params
        if unit := params.get("plant_unit"):
            queryset = queryset.filter(line__department__plant_unit_id=unit)
        if department := params.get("department"):
            queryset = queryset.filter(line__department_id=department)
        if line := params.get("line"):
            queryset = queryset.filter(line_id=line)
        if parent := params.get("parent"):
            queryset = queryset.filter(parent_id=parent)
        if params.get("root") == "true":
            queryset = queryset.filter(parent__isnull=True)
        if (archived := params.get("is_archived")) in {"true", "false"}:
            queryset = queryset.filter(is_archived=archived == "true")
        else:
            queryset = queryset.filter(is_archived=False)
        if status_filter := params.get("status"):
            queryset = queryset.filter(status=status_filter)
        if search := params.get("search"):
            queryset = queryset.filter(Q(name__icontains=search) | Q(code__icontains=search))
        return queryset

    @action(detail=False, methods=["get"], permission_classes=[CapabilityPermission])
    def autocomplete(self, request):
        term = (request.query_params.get("q") or "").strip()
        if len(term) < 3:
            return Response([])
        queryset = (
            Asset.objects.select_related(
                "line", "line__department", "line__department__plant_unit", "parent"
            )
            .filter(is_archived=False)
            .filter(Q(name__icontains=term) | Q(code__icontains=term))
            .order_by("path")[:20]
        )
        return Response(AssetAutocompleteSerializer(queryset, many=True).data)

    @action(
        detail=True,
        methods=["post", "delete"],
        url_path="photo",
        parser_classes=[MultiPartParser, FormParser],
    )
    def photo(self, request, pk=None):
        """Envia, substitui ou remove a foto do ativo (admin ou analista)."""
        asset = self.get_object()

        if request.method == "DELETE":
            if asset.photo:
                asset.photo.delete(save=True)
            return Response(status=status.HTTP_204_NO_CONTENT)

        upload = request.FILES.get("photo") or request.FILES.get("file")
        if upload is None:
            return Response(
                {"detail": "Envie a imagem no campo 'photo'."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        if upload.size > 5 * 1024 * 1024:
            return Response(
                {"detail": "A imagem deve ter no máximo 5 MB."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        content_type = getattr(upload, "content_type", "") or ""
        if not content_type.startswith("image/"):
            return Response(
                {"detail": "O arquivo enviado não é uma imagem."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        if asset.photo:
            asset.photo.delete(save=False)
        extension = (upload.name or "foto.jpg").rsplit(".", 1)[-1].lower()[:5]
        asset.photo.save(f"{asset.id}.{extension}", upload, save=True)
        return Response(
            AssetSerializer(asset, context=self.get_serializer_context()).data,
            status=status.HTTP_200_OK,
        )

    @action(detail=True, methods=["post"])
    def move(self, request, pk=None):
        asset = self.get_object()
        parent_id = request.data.get("parent")
        line_id = request.data.get("line")
        parent = Asset.objects.filter(pk=parent_id).first() if parent_id else None
        line = ProductionLine.objects.filter(pk=line_id).first() if line_id else None
        services.move_asset(asset, parent=parent, line=line)
        return Response(AssetSerializer(asset, context=self.get_serializer_context()).data)

    @action(detail=True, methods=["post"])
    def archive(self, request, pk=None):
        asset = self.get_object()
        services.archive_asset(asset)
        return Response(AssetSerializer(asset, context=self.get_serializer_context()).data)

    @action(detail=True, methods=["post"])
    def unarchive(self, request, pk=None):
        asset = self.get_object()
        services.unarchive_asset(asset)
        return Response(AssetSerializer(asset, context=self.get_serializer_context()).data)


class InventoryTreeView(APIView):
    """Árvore completa (unidades → departamentos → linhas → ativos aninhados)."""

    permission_classes = [CapabilityPermission]
    safe_capability = "inventory.view"
    capability = "inventory.view"

    def get(self, request):
        units = PlantUnit.objects.order_by("name")
        if unit_filter := request.query_params.get("plant_unit"):
            units = units.filter(id=unit_filter)
        departments = Department.objects.select_related("plant_unit").order_by("name")
        lines = ProductionLine.objects.select_related("department").order_by("name")
        assets = Asset.objects.filter(is_archived=False).order_by("path")

        by_unit: dict = {unit.id: {"id": str(unit.id), "name": unit.name, "code": unit.code,
                                   "type": "plant_unit", "departments": []} for unit in units}
        dept_index: dict = {}
        for dept in departments:
            unit_node = by_unit.get(dept.plant_unit_id)
            if unit_node is None:
                continue
            node = {"id": str(dept.id), "name": dept.name, "code": dept.code,
                    "type": "department", "lines": []}
            unit_node["departments"].append(node)
            dept_index[dept.id] = node

        line_index: dict = {}
        for line in lines:
            dept_node = dept_index.get(line.department_id)
            if dept_node is None:
                continue
            node = {"id": str(line.id), "name": line.name, "code": line.code,
                    "type": "line", "assets": []}
            dept_node["lines"].append(node)
            line_index[line.id] = node

        asset_index: dict = {}
        for asset in assets:
            node = {
                "id": str(asset.id),
                "name": asset.name,
                "code": asset.code,
                "type": "asset",
                "status": asset.status,
                "depth": asset.depth,
                "children": [],
            }
            asset_index[asset.id] = node
            if asset.parent_id and asset.parent_id in asset_index:
                asset_index[asset.parent_id]["children"].append(node)
            elif line_node := line_index.get(asset.line_id):
                line_node["assets"].append(node)

        return Response(list(by_unit.values()))


class NodeOrdersView(APIView):
    """Ordens vinculadas a um nó, agregando descendentes quando aplicável."""

    permission_classes = [CapabilityPermission]
    capability = "inventory.view"

    def get(self, request, node_type: str, node_id):
        from apps.maintenance.serializers import OrderListSerializer

        node = services.resolve_node(node_type, node_id)
        queryset = services.orders_for_node(node_type, node).order_by("-opened_at")
        paginator = StandardPagination()
        page = paginator.paginate_queryset(queryset, request, view=self)
        serializer = OrderListSerializer(page, many=True, context={"request": request})
        response = paginator.get_paginated_response(serializer.data)
        response.data["node"] = {
            "id": str(node.id),
            "name": node.name,
            "type": node_type,
        }
        return response
