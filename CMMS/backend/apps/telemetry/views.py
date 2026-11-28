"""API de telemetria: fontes, tempo real, histórico e séries."""

from __future__ import annotations

import json
from datetime import datetime, timedelta

from django.db.models import Q
from django.http import HttpResponse
from django.utils import timezone
from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response

from apps.accounts.permissions import CapabilityPermission
from apps.api_keys.permissions import HasApiScope
from apps.core.pagination import StandardPagination
from apps.telemetry import services
from apps.telemetry.models import TelemetrySource
from apps.telemetry.serializers import TelemetryMessageSerializer, TelemetrySourceSerializer


def parse_datetime(value: str | None):
    if not value:
        return None
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    if timezone.is_naive(parsed):
        parsed = timezone.make_aware(parsed, timezone.get_current_timezone())
    return parsed


class TelemetrySourceViewSet(viewsets.ModelViewSet):
    permission_classes = [CapabilityPermission, HasApiScope]
    capability = "telemetry.manage"
    safe_capability = "telemetry.view"
    serializer_class = TelemetrySourceSerializer

    def get_required_scopes(self):
        return ["telemetry:read"]

    def get_queryset(self):
        queryset = TelemetrySource.objects.select_related(
            "asset", "asset__line", "asset__line__department",
            "asset__line__department__plant_unit",
        )
        params = self.request.query_params
        if asset := params.get("asset"):
            queryset = queryset.filter(asset_id=asset)
        if (is_active := params.get("is_active")) in {"true", "false"}:
            queryset = queryset.filter(is_active=is_active == "true")
        if search := params.get("search"):
            queryset = queryset.filter(
                Q(asset__name__icontains=search)
                | Q(asset__code__icontains=search)
                | Q(topic__icontains=search)
            )
        return queryset

    def list(self, request, *args, **kwargs):
        queryset = self.get_queryset()
        communication = request.query_params.get("communication")
        items = list(queryset)
        if communication == "online":
            items = [item for item in items if not item.is_offline]
        elif communication in {"offline", "sem_comunicacao"}:
            items = [item for item in items if item.is_offline]
        page = self.paginate_queryset(items)
        serializer = self.get_serializer(page, many=True)
        return self.get_paginated_response(serializer.data)

    @action(detail=True, methods=["get"])
    def latest(self, request, pk=None):
        source = self.get_object()
        since = parse_datetime(request.query_params.get("since"))
        limit = min(int(request.query_params.get("limit", 20)), 200)
        messages = services.latest_messages(source, since=since, limit=limit)
        latest_payload = messages[0].payload if messages else None
        return Response(
            {
                "source": TelemetrySourceSerializer(source).data,
                "latest_payload": latest_payload,
                "messages": TelemetryMessageSerializer(messages, many=True).data,
                "server_time": timezone.now().isoformat(),
            }
        )

    @action(detail=True, methods=["get"])
    def messages(self, request, pk=None):
        source = self.get_object()
        start, end = services.parse_range(request.query_params)
        queryset = services.messages_in_range(source, start, end)
        paginator = StandardPagination()
        page = paginator.paginate_queryset(queryset, request, view=self)
        serializer = TelemetryMessageSerializer(page, many=True)
        response = paginator.get_paginated_response(serializer.data)
        response.data["range"] = {
            "start": start.isoformat() if start else None,
            "end": end.isoformat() if end else None,
        }
        return response

    @action(detail=True, methods=["get"])
    def series(self, request, pk=None):
        source = self.get_object()
        variable = (request.query_params.get("variable") or "").strip()
        if not variable:
            return Response(
                {"detail": "Informe a variável a ser plotada."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        start, end = services.parse_range(request.query_params)
        if end is None:
            end = timezone.now()
        if start is None:
            start = end - timedelta(days=1)
        return Response(services.build_series(source, variable, start, end))

    @action(detail=True, methods=["get"], url_path="export")
    def export(self, request, pk=None):
        """Exporta em JSON as mensagens filtradas por período."""
        source = self.get_object()
        start, end = services.parse_range(request.query_params)
        queryset = services.messages_in_range(source, start, end).order_by("received_at", "id")

        limit = 5000
        total = queryset.count()
        messages = [
            {
                "id": message.id,
                "topic": message.topic,
                "received_at": message.received_at.isoformat(),
                "status": message.status,
                "payload": message.payload,
            }
            for message in queryset[:limit]
        ]
        payload = {
            "exported_at": timezone.now().isoformat(),
            "source": {
                "id": source.id,
                "asset": source.asset.code,
                "asset_name": source.asset.name,
                "topic": source.topic,
            },
            "range": {
                "start": start.isoformat() if start else None,
                "end": end.isoformat() if end else None,
            },
            "count": len(messages),
            "total": total,
            "truncated": total > limit,
            "messages": messages,
        }
        body = json.dumps(payload, ensure_ascii=False, indent=2)
        filename = f"telemetria-{source.asset.code}-{timezone.localtime():%Y%m%d-%H%M}.json"
        response = HttpResponse(body, content_type="application/json; charset=utf-8")
        response["Content-Disposition"] = f'attachment; filename="{filename}"'
        return response
