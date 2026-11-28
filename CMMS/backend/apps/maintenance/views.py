"""API de ordens de manutenção, dashboard e exportação CSV."""

from __future__ import annotations

import csv

from django.http import StreamingHttpResponse
from rest_framework import mixins, status, viewsets
from rest_framework.decorators import action
from rest_framework.permissions import SAFE_METHODS
from rest_framework.response import Response

from apps.accounts.models import User
from apps.accounts.permissions import CapabilityPermission
from apps.api_keys.permissions import HasApiScope
from apps.maintenance import services
from apps.maintenance.models import MaintenanceOrder
from apps.maintenance.serializers import (
    OrderApproveSerializer,
    OrderAssignSerializer,
    OrderCancelSerializer,
    OrderCloseSerializer,
    OrderCreateSerializer,
    OrderDetailSerializer,
    OrderEventSerializer,
    OrderListSerializer,
    OrderReopenSerializer,
)

CAPABILITY_BY_ACTION = {
    "create": "orders.create",
    "approve": "orders.assign",
    "assign": "orders.assign",
    "claim": "orders.progress",
    "start": "orders.progress",
    "close": "orders.close",
    "cancel": "orders.cancel",
    "reopen": "orders.reopen",
    "export": "dashboard.export",
}

ORDERING_WHITELIST = {
    "due_date",
    "-due_date",
    "priority",
    "-priority",
    "opened_at",
    "-opened_at",
    "id",
    "-id",
}

CSV_COLUMNS = [
    "Número",
    "Ativo",
    "Código do ativo",
    "Unidade fabril",
    "Departamento",
    "Linha",
    "Situação",
    "Prioridade",
    "Responsável",
    "Prazo",
    "Abertura",
    "Encerramento",
    "Fora do prazo",
]


class OrderViewSet(
    mixins.ListModelMixin,
    mixins.RetrieveModelMixin,
    mixins.CreateModelMixin,
    viewsets.GenericViewSet,
):
    permission_classes = [CapabilityPermission, HasApiScope]
    capability = "orders.view"

    def initial(self, request, *args, **kwargs):
        self.capability = CAPABILITY_BY_ACTION.get(self.action, "orders.view")
        super().initial(request, *args, **kwargs)

    def get_required_scopes(self):
        if self.request.method in SAFE_METHODS and self.action != "export":
            return ["orders:read"]
        if self.action == "export":
            return ["orders:read"]
        return ["orders:write"]

    def get_queryset(self):
        return MaintenanceOrder.objects.select_related(
            "asset",
            "asset__line",
            "asset__line__department",
            "asset__line__department__plant_unit",
            "assignee",
            "requested_by",
        ).prefetch_related("events")

    def get_serializer_class(self):
        if self.action == "create":
            return OrderCreateSerializer
        if self.action == "retrieve":
            return OrderDetailSerializer
        return OrderListSerializer

    # ------------------------------------------------------------------ listagem
    def list(self, request, *args, **kwargs):
        params = request.query_params
        queryset = services.filter_orders(self.get_queryset(), params, user=request.user)
        ordering = params.get("ordering")
        if ordering in ORDERING_WHITELIST:
            queryset = queryset.order_by(ordering, "-id")
        else:
            queryset = queryset.order_by("-opened_at", "-id")

        annotated = services.annotate_deadline_state(queryset)
        page = self.paginate_queryset(annotated)
        serializer = OrderListSerializer(page, many=True, context=self.get_serializer_context())
        response = self.get_paginated_response(serializer.data)
        response.data["summary"] = services.build_summary(queryset, params)
        return response

    # ------------------------------------------------------------------ criação
    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        order = serializer.save()
        return Response(
            OrderDetailSerializer(order, context=self.get_serializer_context()).data,
            status=status.HTTP_201_CREATED,
        )

    # ------------------------------------------------------------------ transições
    def _transition(self, request, new_status: str, serializer_class=None):
        order = self.get_object()
        data = {}
        if serializer_class is not None:
            serializer = serializer_class(data=request.data)
            serializer.is_valid(raise_exception=True)
            data = dict(serializer.validated_data)
        services.transition(order, new_status, request.user, **data)
        return Response(
            OrderDetailSerializer(order, context=self.get_serializer_context()).data
        )

    @action(detail=True, methods=["post"])
    def approve(self, request, pk=None):
        return self._transition(request, "aberta", OrderApproveSerializer)

    @action(detail=True, methods=["post"])
    def start(self, request, pk=None):
        return self._transition(request, "em_execucao")

    @action(detail=True, methods=["post"])
    def close(self, request, pk=None):
        return self._transition(request, "encerrada", OrderCloseSerializer)

    @action(detail=True, methods=["post"])
    def cancel(self, request, pk=None):
        return self._transition(request, "cancelada", OrderCancelSerializer)

    @action(detail=True, methods=["post"])
    def reopen(self, request, pk=None):
        return self._transition(request, "aberta", OrderReopenSerializer)

    @action(detail=True, methods=["post"])
    def assign(self, request, pk=None):
        order = self.get_object()
        serializer = OrderAssignSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        assignee_id = serializer.validated_data.get("assignee")
        assignee = User.objects.filter(pk=assignee_id).first() if assignee_id else None
        services.assign_order(order, request.user, assignee)
        return Response(
            OrderDetailSerializer(order, context=self.get_serializer_context()).data
        )

    @action(detail=True, methods=["post"])
    def claim(self, request, pk=None):
        order = self.get_object()
        services.assign_order(order, request.user, request.user)
        return Response(
            OrderDetailSerializer(order, context=self.get_serializer_context()).data
        )

    @action(detail=True, methods=["get"])
    def events(self, request, pk=None):
        order = self.get_object()
        return Response(OrderEventSerializer(services.events_for(order), many=True).data)

    # -------------------------------------------------------------------- export
    @action(detail=False, methods=["get"], url_path="export")
    def export(self, request):
        params = request.query_params
        queryset = (
            services.filter_orders(self.get_queryset(), params, user=request.user)
            .order_by("due_date", "id")
        )
        if not queryset.exists():
            return Response(
                {"detail": "Nenhuma ordem encontrada para os filtros aplicados."},
                status=status.HTTP_404_NOT_FOUND,
            )

        def rows():
            yield "\ufeff"
            buffer = _Echo()
            writer = csv.writer(buffer)
            writer.writerow(CSV_COLUMNS)
            yield buffer.value()
            for order in queryset.iterator(chunk_size=200):
                writer.writerow(
                    [
                        order.number,
                        order.asset.name,
                        order.asset.code,
                        order.asset.line.department.plant_unit.name,
                        order.asset.line.department.name,
                        order.asset.line.name,
                        order.get_status_display(),
                        order.get_priority_display(),
                        order.assignee.full_name if order.assignee_id else "",
                        order.due_date.isoformat() if order.due_date else "",
                        order.opened_at.strftime("%Y-%m-%d %H:%M"),
                        order.closed_at.strftime("%Y-%m-%d %H:%M") if order.closed_at else "",
                        "sim" if order.closed_late else "não",
                    ]
                )
                yield buffer.value()

        response = StreamingHttpResponse(rows(), content_type="text/csv; charset=utf-8")
        response["Content-Disposition"] = 'attachment; filename="ordens-manutencao.csv"'
        return response


class _Echo:
    """Buffer mínimo usado para escrever CSV em streaming."""

    def __init__(self):
        self._value = ""

    def write(self, value):
        self._value += value
        return value

    def value(self) -> str:
        value, self._value = self._value, ""
        return value
