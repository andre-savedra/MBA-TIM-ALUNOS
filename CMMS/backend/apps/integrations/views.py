"""API das integrações: relatórios Power BI e administração do MCP."""

from __future__ import annotations

from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.permissions import CapabilityPermission, IsAdminRole
from apps.api_keys.permissions import HasApiScope
from apps.core.pagination import StandardPagination
from apps.integrations import powerbi
from apps.integrations.models import McpAuditLog, McpSettings, MqttSettings, PowerBiReport
from apps.integrations.serializers import (
    McpAuditLogSerializer,
    McpSettingsSerializer,
    MqttSettingsSerializer,
    PowerBiReportSerializer,
)


class PowerBiReportViewSet(viewsets.ModelViewSet):
    permission_classes = [CapabilityPermission, HasApiScope]
    capability = "powerbi.manage"
    safe_capability = "powerbi.view"
    serializer_class = PowerBiReportSerializer

    def initial(self, request, *args, **kwargs):
        read_actions = {"list", "retrieve", "embed_token"}
        self.capability = "powerbi.view" if self.action in read_actions else "powerbi.manage"
        super().initial(request, *args, **kwargs)

    def get_required_scopes(self):
        return ["dashboard:read"]

    def get_queryset(self):
        queryset = PowerBiReport.objects.all().order_by("name")
        if self.request.user.role != "admin":
            queryset = queryset.filter(is_active=True)
        return queryset

    def list(self, request, *args, **kwargs):
        reports = list(self.get_queryset())
        if request.user.role != "admin":
            reports = [report for report in reports if report.allows(request.user.role)]
        page = self.paginate_queryset(reports)
        serializer = self.get_serializer(page, many=True)
        return self.get_paginated_response(serializer.data)

    @action(detail=True, methods=["post"], url_path="embed-token")
    def embed_token(self, request, pk=None):
        report = self.get_object()
        if not report.is_active:
            return Response(
                {"detail": "Relatório inativo."}, status=status.HTTP_403_FORBIDDEN
            )
        if not report.allows(request.user.role):
            return Response(
                {"detail": "Seu perfil não tem acesso a este relatório."},
                status=status.HTTP_403_FORBIDDEN,
            )
        return Response(powerbi.generate_embed_token(report))


class McpSettingsView(APIView):
    """Leitura e alteração da configuração do servidor MCP."""

    permission_classes = [IsAdminRole]

    def get(self, request):
        return Response(McpSettingsSerializer(McpSettings.load()).data)

    def patch(self, request):
        instance = McpSettings.load()
        serializer = McpSettingsSerializer(instance, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return Response(serializer.data)


class McpAuditLogView(APIView):
    """Consulta paginada da auditoria de chamadas MCP."""

    permission_classes = [IsAdminRole]

    def get(self, request):
        queryset = McpAuditLog.objects.select_related("service_user").order_by("-created_at")
        if tool := request.query_params.get("tool"):
            queryset = queryset.filter(tool=tool)
        if (success := request.query_params.get("success")) in {"true", "false"}:
            queryset = queryset.filter(success=success == "true")
        paginator = StandardPagination()
        page = paginator.paginate_queryset(queryset, request, view=self)
        return paginator.get_paginated_response(McpAuditLogSerializer(page, many=True).data)


class McpToolsView(APIView):
    """Lista as ferramentas MCP disponíveis para conferência do ADMIN."""

    permission_classes = [IsAdminRole]

    def get(self, request):
        from apps.integrations.mcp_server import TOOLS

        return Response(
            [
                {
                    "name": tool.__name__,
                    "description": (tool.__doc__ or "").strip(),
                }
                for tool in TOOLS
            ]
        )


class MqttSettingsView(APIView):
    """Configuração e situação da conexão MQTT (somente ADMIN)."""

    permission_classes = [IsAdminRole]

    def get(self, request):
        return Response(MqttSettingsSerializer(MqttSettings.load()).data)

    def patch(self, request):
        instance = MqttSettings.load()
        serializer = MqttSettingsSerializer(instance, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return Response(serializer.data)
