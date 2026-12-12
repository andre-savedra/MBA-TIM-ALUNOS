from __future__ import annotations

import csv
from datetime import datetime

from django.conf import settings
from django.db.models import Case, F, IntegerField, Value, When
from django.http import StreamingHttpResponse
from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response

from apps.accounts.permissions import HasCapability
from apps.api_keys.permissions import HasApiScope
from apps.maintenance.models import OPEN_STATUSES, MaintenanceOrder
from apps.maintenance.serializers import (
    ApproveSerializer,
    AssignSerializer,
    CancelSerializer,
    CloseSerializer,
    OrderCreateSerializer,
    OrderDetailSerializer,
    OrderListSerializer,
    OrderUpdateSerializer,
    ReopenSerializer,
    StartSerializer,
)
from apps.maintenance.services import (
    assign,
    create_request,
    dashboard_summary,
    order_filters,
    transition,
    update_order_fields,
    with_due_state,
)

PRIORITY_ORDER = Case(
    When(priority=MaintenanceOrder.Priority.BAIXA, then=Value(0)),
    When(priority=MaintenanceOrder.Priority.MEDIA, then=Value(1)),
    When(priority=MaintenanceOrder.Priority.ALTA, then=Value(2)),
    When(priority=MaintenanceOrder.Priority.CRITICA, then=Value(3)),
    default=Value(1),
    output_field=IntegerField(),
)


class OrderPermissionMixin:
    capability_by_action = {
        "list": "orders.view",
        "retrieve": "orders.view",
        "export": "orders.view",
        "summary": "orders.view",
        "create": "orders.create",
        "partial_update": "orders.manage",
        "update": "orders.manage",
        "approve": "orders.manage",
        "start": "orders.transition",
        "close": "orders.close",
        "cancel": "orders.cancel",
        "reopen": "orders.reopen",
        "assign": "orders.view",
    }
    write_actions = {
        "create",
        "partial_update",
        "update",
        "approve",
        "start",
        "close",
        "cancel",
        "reopen",
        "assign",
    }

    def get_permissions(self):
        self.required_capability = self.capability_by_action.get(self.action, "orders.view")
        self.required_api_scope = (
            "orders:write" if self.action in self.write_actions else "orders:read"
        )
        return [HasCapability(), HasApiScope()]


class OrderViewSet(OrderPermissionMixin, viewsets.ModelViewSet):
    queryset = MaintenanceOrder.objects.all()
    serializer_class = OrderListSerializer
    http_method_names = ["get", "post", "patch", "put", "head", "options"]

    def get_queryset(self):
        qs = MaintenanceOrder.objects.select_related(
            "asset",
            "asset__plant_unit",
            "asset__department",
            "asset__line",
            "assignee",
            "created_by",
        )
        qs = order_filters(qs, self.request.query_params)
        ordering = self.request.query_params.get("ordering", "-created_at")
        return self.apply_ordering(qs, ordering)

    def apply_ordering(self, qs, ordering: str):  # noqa: ANN001, ANN201
        descending = ordering.startswith("-")
        field = ordering.lstrip("-")
        if field == "priority":
            qs = qs.annotate(priority_rank=PRIORITY_ORDER)
            return qs.order_by("-priority_rank" if descending else "priority_rank", "number")
        if field == "due_date":
            expr = (
                F("due_date").desc(nulls_last=True)
                if descending
                else F("due_date").asc(nulls_last=True)
            )
            return qs.order_by(expr, "number")
        allowed = {"number", "opened_at", "created_at", "status"}
        if field not in allowed:
            field = "created_at"
            descending = True
        return qs.order_by(f"{'-' if descending else ''}{field}")

    def get_serializer_class(self):  # noqa: ANN201
        if self.action in {"list", "export"}:
            return OrderListSerializer
        if self.action == "create":
            return OrderCreateSerializer
        if self.action in {"partial_update", "update"}:
            return OrderUpdateSerializer
        return OrderDetailSerializer

    def list(self, request, *args, **kwargs):  # noqa: ANN002, ANN003
        queryset = self.get_queryset()
        page = self.paginate_queryset(queryset)
        data = OrderListSerializer(
            page if page is not None else queryset, many=True, context={"request": request}
        ).data
        summary = dashboard_summary(queryset, request.query_params)
        annotated = with_due_state(queryset)
        sections = {}
        for state in ("atrasada", "vencendo", "no_prazo"):
            section_qs = annotated.filter(status__in=OPEN_STATUSES, due_state=state).order_by(
                "due_date", "number"
            )[:5]
            sections[state] = OrderListSerializer(
                section_qs, many=True, context={"request": request}
            ).data
        if page is not None:
            response = self.get_paginated_response(data)
            response.data["summary"] = summary
            response.data["sections"] = sections
            return response
        return Response(
            {"count": len(data), "results": data, "summary": summary, "sections": sections}
        )

    def retrieve(self, request, *args, **kwargs):  # noqa: ANN002, ANN003
        order = self.get_object()
        return Response(OrderDetailSerializer(order, context={"request": request}).data)

    def create(self, request, *args, **kwargs):  # noqa: ANN002, ANN003
        serializer = OrderCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        order = create_request(
            asset=data["asset"],
            description=data["description"],
            priority=data["priority"],
            user=request.user,
            due_date=data.get("due_date"),
            status=data.get("status", MaintenanceOrder.Status.SOLICITADA),
        )
        return Response(
            OrderDetailSerializer(order, context={"request": request}).data,
            status=status.HTTP_201_CREATED,
        )

    def partial_update(self, request, *args, **kwargs):  # noqa: ANN002, ANN003
        order = self.get_object()
        serializer = OrderUpdateSerializer(data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        order = update_order_fields(order, request.user, **serializer.validated_data)
        return Response(OrderDetailSerializer(order, context={"request": request}).data)

    def _transition(self, request, pk, new_status, serializer_class):  # noqa: ANN001
        order = self.get_object()
        serializer = serializer_class(data=request.data)
        serializer.is_valid(raise_exception=True)
        order = transition(order, new_status, request.user, **serializer.validated_data)
        return Response(OrderDetailSerializer(order, context={"request": request}).data)

    @action(detail=True, methods=["post"])
    def approve(self, request, pk=None):  # noqa: ANN001
        return self._transition(request, pk, MaintenanceOrder.Status.ABERTA, ApproveSerializer)

    @action(detail=True, methods=["post"])
    def start(self, request, pk=None):  # noqa: ANN001
        return self._transition(request, pk, MaintenanceOrder.Status.EM_EXECUCAO, StartSerializer)

    @action(detail=True, methods=["post"])
    def close(self, request, pk=None):  # noqa: ANN001
        return self._transition(request, pk, MaintenanceOrder.Status.ENCERRADA, CloseSerializer)

    @action(detail=True, methods=["post"])
    def cancel(self, request, pk=None):  # noqa: ANN001
        return self._transition(request, pk, MaintenanceOrder.Status.CANCELADA, CancelSerializer)

    @action(detail=True, methods=["post"])
    def reopen(self, request, pk=None):  # noqa: ANN001
        return self._transition(request, pk, MaintenanceOrder.Status.ABERTA, ReopenSerializer)

    @action(detail=True, methods=["post"])
    def assign(self, request, pk=None):  # noqa: ANN001
        order = self.get_object()
        serializer = AssignSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        order = assign(order, serializer.validated_data["assignee"], request.user)
        return Response(OrderDetailSerializer(order, context={"request": request}).data)

    @action(detail=False, methods=["get"])
    def summary(self, request):  # noqa: ANN001
        qs = order_filters(MaintenanceOrder.objects.select_related("asset"), request.query_params)
        return Response(dashboard_summary(qs, request.query_params))

    @action(detail=False, methods=["get"])
    def export(self, request):  # noqa: ANN001
        qs = order_filters(
            MaintenanceOrder.objects.select_related(
                "asset", "asset__plant_unit", "asset__line", "asset__department", "assignee"
            ),
            request.query_params,
        ).order_by("number")
        count = qs.count()
        if count == 0:
            return Response(
                {"detail": "Não há dados para exportar com os filtros informados."},
                status=status.HTTP_404_NOT_FOUND,
            )
        max_rows = int(getattr(settings, "CSV_EXPORT_MAX_ROWS", 50000))
        if count > max_rows:
            return Response(
                {
                    "detail": (
                        f"A exportação tem {count} linhas e excede o limite de {max_rows}. "
                        "Refine os filtros."
                    )
                },
                status=status.HTTP_400_BAD_REQUEST,
            )

        def rows():  # noqa: ANN202
            yield "\ufeff"
            buffer = _Echo()
            writer = csv.writer(buffer, delimiter=";", lineterminator="\r\n")
            writer.writerow(
                [
                    "numero",
                    "ativo",
                    "unidade_fabril",
                    "linha",
                    "situacao",
                    "prioridade",
                    "responsavel",
                    "prazo",
                    "data_abertura",
                ]
            )
            yield buffer.pop()
            for order in qs.iterator(chunk_size=500):
                responsible = "Sem responsável"
                if order.assignee:
                    responsible = (
                        order.assignee.display_name
                        if order.assignee.is_active
                        else "Sem responsável ativo"
                    )
                opened = order.opened_at or order.created_at
                writer.writerow(
                    [
                        order.number,
                        f"{order.asset.code} - {order.asset.name}",
                        order.asset.plant_unit.name,
                        order.asset.line.name,
                        order.get_status_display(),
                        order.get_priority_display(),
                        responsible,
                        order.due_date.strftime("%d/%m/%Y") if order.due_date else "",
                        opened.strftime("%d/%m/%Y %H:%M") if opened else "",
                    ]
                )
                yield buffer.pop()

        response = StreamingHttpResponse(rows(), content_type="text/csv; charset=utf-8")
        filename = f"ordens-manutencao-{datetime.now().strftime('%Y%m%d-%H%M')}.csv"
        response["Content-Disposition"] = f'attachment; filename="{filename}"'
        return response


class _Echo:
    """Buffer mínimo compatível com csv.writer para streaming."""

    def __init__(self) -> None:
        self.value = ""

    def write(self, value: str) -> str:
        self.value += value
        return value

    def pop(self) -> str:
        value, self.value = self.value, ""
        return value
