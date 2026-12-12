from __future__ import annotations

from django.core.exceptions import ValidationError as DjangoValidationError
from django.db.models import Case, IntegerField, Q, Value, When
from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import ValidationError
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.permissions import HasCapability
from apps.api_keys.permissions import HasApiScope
from apps.inventory.models import Asset, Department, PlantUnit, ProductionLine
from apps.inventory.serializers import (
    AssetAutocompleteSerializer,
    AssetSerializer,
    DepartmentSerializer,
    LineAutocompleteSerializer,
    PlantUnitSerializer,
    ProductionLineSerializer,
)
from apps.inventory.services import archive_node, get_node, node_orders

MIN_AUTOCOMPLETE_CHARS = 3


class InventoryPermissionMixin:
    read_capability = "inventory.view"
    write_capability = "inventory.manage"

    def get_permissions(self):
        write = self.action in {
            "create",
            "update",
            "partial_update",
            "destroy",
            "archive",
        }
        self.required_capability = self.write_capability if write else self.read_capability
        self.required_api_scope = "inventory:write" if write else "inventory:read"
        return [HasCapability(), HasApiScope()]


class SearchFilterMixin:
    search_fields: tuple[str, ...] = ("name", "code")

    def apply_search(self, queryset):  # noqa: ANN001, ANN201
        q = self.request.query_params.get("search", "").strip()
        if q:
            from django.db.models import Q

            condition = Q()
            for field in self.search_fields:
                condition |= Q(**{f"{field}__icontains": q})
            queryset = queryset.filter(condition)
        return queryset


def _duplicate_error(exc: DjangoValidationError) -> Response:
    message = exc.messages[0] if getattr(exc, "messages", None) else str(exc)
    return Response({"detail": message}, status=status.HTTP_400_BAD_REQUEST)


class PlantUnitViewSet(SearchFilterMixin, InventoryPermissionMixin, viewsets.ModelViewSet):
    queryset = PlantUnit.objects.all()
    serializer_class = PlantUnitSerializer

    def get_queryset(self):
        qs = PlantUnit.objects.all()
        if self.request.query_params.get("include_archived") != "true":
            qs = qs.active()
        return self.apply_search(qs).order_by("name")

    def destroy(self, request, *args, **kwargs):  # noqa: ANN002, ANN003
        try:
            return super().destroy(request, *args, **kwargs)
        except DjangoValidationError as exc:
            return _duplicate_error(exc)

    @action(detail=True, methods=["post"])
    def archive(self, request, pk=None):  # noqa: ANN001
        node = self.get_object()
        archive_node("plant_unit", node, archived=request.data.get("archived", True))
        return Response(self.get_serializer(node).data)

    @action(detail=True, methods=["get"])
    def orders(self, request, pk=None):  # noqa: ANN001
        return _orders_response("plant_unit", self.get_object())


class DepartmentViewSet(SearchFilterMixin, InventoryPermissionMixin, viewsets.ModelViewSet):
    queryset = Department.objects.select_related("plant_unit").all()
    serializer_class = DepartmentSerializer

    def get_queryset(self):
        qs = Department.objects.select_related("plant_unit").all()
        if self.request.query_params.get("include_archived") != "true":
            qs = qs.active()
        unit = self.request.query_params.get("plant_unit")
        if unit:
            qs = qs.filter(plant_unit_id=unit)
        return self.apply_search(qs).order_by("name")

    def destroy(self, request, *args, **kwargs):  # noqa: ANN002, ANN003
        try:
            return super().destroy(request, *args, **kwargs)
        except DjangoValidationError as exc:
            return _duplicate_error(exc)

    @action(detail=True, methods=["post"])
    def archive(self, request, pk=None):  # noqa: ANN001
        node = self.get_object()
        archive_node("department", node, archived=request.data.get("archived", True))
        return Response(self.get_serializer(node).data)

    @action(detail=True, methods=["get"])
    def orders(self, request, pk=None):  # noqa: ANN001
        return _orders_response("department", self.get_object())


class ProductionLineViewSet(SearchFilterMixin, InventoryPermissionMixin, viewsets.ModelViewSet):
    queryset = ProductionLine.objects.select_related("department", "department__plant_unit").all()
    serializer_class = ProductionLineSerializer

    def get_queryset(self):
        qs = ProductionLine.objects.select_related("department", "department__plant_unit").all()
        if self.request.query_params.get("include_archived") != "true":
            qs = qs.active()
        if self.request.query_params.get("department"):
            qs = qs.filter(department_id=self.request.query_params["department"])
        if self.request.query_params.get("plant_unit"):
            qs = qs.filter(department__plant_unit_id=self.request.query_params["plant_unit"])
        return self.apply_search(qs).order_by("name")

    def destroy(self, request, *args, **kwargs):  # noqa: ANN002, ANN003
        try:
            return super().destroy(request, *args, **kwargs)
        except DjangoValidationError as exc:
            return _duplicate_error(exc)

    @action(detail=True, methods=["post"])
    def archive(self, request, pk=None):  # noqa: ANN001
        node = self.get_object()
        archive_node("line", node, archived=request.data.get("archived", True))
        return Response(self.get_serializer(node).data)

    @action(detail=True, methods=["get"])
    def orders(self, request, pk=None):  # noqa: ANN001
        return _orders_response("line", self.get_object())

    @action(detail=False, methods=["get"], url_path="autocomplete")
    def autocomplete(self, request):  # noqa: ANN001
        q = request.query_params.get("q", "").strip()
        if len(q) < MIN_AUTOCOMPLETE_CHARS:
            raise ValidationError(
                {"detail": f"Informe ao menos {MIN_AUTOCOMPLETE_CHARS} caracteres para buscar."}
            )
        qs = (
            ProductionLine.objects.select_related("department", "department__plant_unit")
            .filter(is_archived=False)
            .filter(Q(name__icontains=q) | Q(code__icontains=q))
            .annotate(
                relevance=Case(
                    When(code__istartswith=q, then=Value(0)),
                    When(name__istartswith=q, then=Value(0)),
                    default=Value(1),
                    output_field=IntegerField(),
                )
            )
            .order_by("relevance", "name")[:20]
        )
        return Response(LineAutocompleteSerializer(qs, many=True).data)


class AssetViewSet(SearchFilterMixin, InventoryPermissionMixin, viewsets.ModelViewSet):
    queryset = Asset.objects.select_related("plant_unit", "department", "line", "parent").all()
    serializer_class = AssetSerializer

    def get_queryset(self):
        qs = Asset.objects.select_related("plant_unit", "department", "line", "parent").all()
        if (
            self.request.query_params.get("include_archived") != "true"
            and self.action != "retrieve"
        ):
            qs = qs.filter(is_archived=False)
        for param, field in (
            ("plant_unit", "plant_unit_id"),
            ("department", "department_id"),
            ("line", "line_id"),
            ("parent", "parent_id"),
            ("operational_status", "operational_status"),
        ):
            value = self.request.query_params.get(param)
            if value:
                qs = qs.filter(**{field: value})
        if self.request.query_params.get("root") == "true":
            qs = qs.filter(parent__isnull=True)
        return self.apply_search(qs).order_by("path")

    def destroy(self, request, *args, **kwargs):  # noqa: ANN002, ANN003
        try:
            return super().destroy(request, *args, **kwargs)
        except DjangoValidationError as exc:
            return _duplicate_error(exc)

    @action(detail=True, methods=["post"])
    def archive(self, request, pk=None):  # noqa: ANN001
        node = self.get_object()
        archive_node("asset", node, archived=request.data.get("archived", True))
        return Response(self.get_serializer(node).data)

    @action(detail=True, methods=["get"])
    def orders(self, request, pk=None):  # noqa: ANN001
        return _orders_response("asset", self.get_object())

    @action(detail=False, methods=["get"], url_path="autocomplete")
    def autocomplete(self, request):  # noqa: ANN001
        q = request.query_params.get("q", "").strip()
        if len(q) < MIN_AUTOCOMPLETE_CHARS:
            raise ValidationError(
                {"detail": f"Informe ao menos {MIN_AUTOCOMPLETE_CHARS} caracteres para buscar."}
            )
        qs = (
            Asset.objects.select_related("plant_unit", "department", "line", "parent")
            .filter(is_archived=False)
            .filter(Q(name__icontains=q) | Q(code__icontains=q))
            .annotate(
                relevance=Case(
                    When(code__istartswith=q, then=Value(0)),
                    When(name__istartswith=q, then=Value(0)),
                    default=Value(1),
                    output_field=IntegerField(),
                )
            )
            .order_by("relevance", "name")[:20]
        )
        return Response(AssetAutocompleteSerializer(qs, many=True).data)


class InventoryTreeView(APIView):
    permission_classes = [IsAuthenticated, HasCapability, HasApiScope]
    required_capability = "inventory.view"
    required_api_scope = "inventory:read"

    def get(self, request):  # noqa: ANN001
        from apps.inventory.services import build_tree

        include_archived = request.query_params.get("include_archived") == "true"
        return Response({"tree": build_tree(include_archived=include_archived)})


class NodeDetailView(APIView):
    permission_classes = [IsAuthenticated, HasCapability, HasApiScope]
    required_capability = "inventory.view"
    required_api_scope = "inventory:read"

    def get(self, request, kind: str, pk):  # noqa: ANN001
        try:
            normalized, node = get_node(kind, pk)
        except DjangoValidationError as exc:
            raise ValidationError(
                {"detail": exc.messages[0] if getattr(exc, "messages", None) else str(exc)}
            ) from exc
        from apps.maintenance.serializers import OrderListSerializer

        orders = node_orders(normalized, node).order_by("-created_at")
        serialized = OrderListSerializer(
            orders, many=True, context={"request": request, "origin": True}
        ).data
        payload = {
            "kind": normalized,
            "id": str(node.pk),
            "name": node.name,
            "code": node.code,
            "path": getattr(node, "path", ""),
            "orders": serialized,
            "orders_count": len(serialized),
            "empty": len(serialized) == 0,
            "empty_message": (
                "Nenhuma ordem de manutenção vinculada a este nó do inventário."
                if not serialized
                else ""
            ),
        }
        if hasattr(node, "operational_status"):
            payload["operational_status"] = node.operational_status
        return Response(payload)


def _orders_response(kind: str, node) -> Response:  # noqa: ANN001
    from apps.maintenance.serializers import OrderListSerializer

    orders = node_orders(kind, node).order_by("-created_at")
    return Response(
        {
            "orders": OrderListSerializer(orders, many=True, context={"origin": True}).data,
            "count": orders.count(),
        }
    )
