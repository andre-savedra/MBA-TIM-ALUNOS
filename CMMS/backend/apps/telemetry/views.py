from __future__ import annotations

from django.db.models import Max, Q
from rest_framework import viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import ValidationError
from rest_framework.response import Response

from apps.accounts.permissions import HasCapability
from apps.api_keys.permissions import HasApiScope
from apps.inventory.models import Asset
from apps.telemetry.models import TelemetrySource
from apps.telemetry.serializers import (
    AssetWithoutSourceSerializer,
    TelemetryMessageSerializer,
    TelemetrySourceSerializer,
)
from apps.telemetry.services import (
    available_variables,
    latest_messages,
    parse_since,
    query_messages,
    series,
)


class TelemetryPermissionMixin:
    def get_permissions(self):
        write = self.action in {"create", "update", "partial_update", "destroy"}
        self.required_capability = "telemetry.manage" if write else "telemetry.view"
        self.required_api_scope = "telemetry:write" if write else "telemetry:read"
        return [HasCapability(), HasApiScope()]


class TelemetrySourceViewSet(TelemetryPermissionMixin, viewsets.ModelViewSet):
    queryset = TelemetrySource.objects.select_related(
        "asset", "asset__line", "asset__department", "asset__plant_unit"
    ).all()
    serializer_class = TelemetrySourceSerializer

    def get_queryset(self):
        qs = TelemetrySource.objects.select_related(
            "asset", "asset__line", "asset__department", "asset__plant_unit"
        ).annotate(last_message_at_annotated=Max("messages__received_at"))
        if self.request.query_params.get("include_inactive") != "true":
            qs = qs.filter(is_active=True)
        asset = self.request.query_params.get("asset")
        if asset:
            qs = qs.filter(asset_id=asset)
        search = (self.request.query_params.get("search") or "").strip()
        if search:
            qs = qs.filter(
                Q(asset__name__icontains=search)
                | Q(asset__code__icontains=search)
                | Q(topic__icontains=search)
            )
        return qs.order_by("asset__path")

    def list(self, request, *args, **kwargs):  # noqa: ANN002, ANN003
        qs = self.get_queryset()
        if request.query_params.get("grouped") == "true":
            connected, disconnected = [], []
            for source in qs:
                data = TelemetrySourceSerializer(source, context={"request": request}).data
                (connected if data["connected"] else disconnected).append(data)
            without_source = Asset.objects.filter(
                telemetry_source__isnull=True, is_archived=False
            ).select_related("line", "plant_unit")
            return Response(
                {
                    "connected": connected,
                    "disconnected": disconnected,
                    "assets_without_source": AssetWithoutSourceSerializer(
                        without_source, many=True
                    ).data,
                    "counts": {
                        "connected": len(connected),
                        "disconnected": len(disconnected),
                        "without_source": without_source.count(),
                    },
                }
            )
        return super().list(request, *args, **kwargs)

    @action(detail=True, methods=["get"])
    def latest(self, request, pk=None):  # noqa: ANN001
        source = self.get_object()
        try:
            since = parse_since(request.query_params.get("since"))
        except ValueError as exc:
            raise ValidationError({"since": str(exc)}) from exc
        messages = list(latest_messages(source, since=since))
        serialized = TelemetryMessageSerializer(messages, many=True).data
        last = messages[0] if messages else None
        return Response(
            {
                "source": str(source.id),
                "asset": source.asset.name,
                "connected": source.is_connected(),
                "last_received_at": last.received_at.isoformat() if last else None,
                "has_recent_data": bool(messages),
                "messages": serialized,
                "latest_payload": last.payload if last else None,
                "count": len(serialized),
            }
        )

    @action(detail=True, methods=["get"])
    def messages(self, request, pk=None):  # noqa: ANN001
        source = self.get_object()
        try:
            start = parse_since(request.query_params.get("start"))
            end = parse_since(request.query_params.get("end"), end_of_day=True)
        except ValueError as exc:
            raise ValidationError({"detail": str(exc)}) from exc
        if start and end and start > end:
            raise ValidationError({"detail": "A data inicial não pode ser posterior à data final."})
        page = max(int(request.query_params.get("page", 1) or 1), 1)
        page_size = min(max(int(request.query_params.get("page_size", 20) or 20), 1), 200)
        qs = query_messages(source, start, end)
        total = qs.count()
        offset = (page - 1) * page_size
        items = qs[offset : offset + page_size]
        return Response(
            {
                "count": total,
                "page": page,
                "page_size": page_size,
                "results": TelemetryMessageSerializer(items, many=True).data,
                "empty": total == 0,
                "empty_message": (
                    "Não há dados de telemetria no período informado." if total == 0 else ""
                ),
            }
        )

    @action(detail=True, methods=["get"])
    def variables(self, request, pk=None):  # noqa: ANN001
        source = self.get_object()
        try:
            start = parse_since(request.query_params.get("start"))
            end = parse_since(request.query_params.get("end"), end_of_day=True)
        except ValueError as exc:
            raise ValidationError({"detail": str(exc)}) from exc
        return Response({"variables": available_variables(source, start, end)})

    @action(detail=True, methods=["get"])
    def series(self, request, pk=None):  # noqa: ANN001
        source = self.get_object()
        variable = (request.query_params.get("variable") or "").strip()
        try:
            start = parse_since(request.query_params.get("start"))
            end = parse_since(request.query_params.get("end"), end_of_day=True)
        except ValueError as exc:
            raise ValidationError({"detail": str(exc)}) from exc
        if start and end and start > end:
            raise ValidationError({"detail": "A data inicial não pode ser posterior à data final."})
        if not variable:
            raise ValidationError(
                {
                    "variable": "Informe a variável.",
                    "variables": available_variables(source, start, end),
                }
            )
        return Response(series(source, variable, start, end))
