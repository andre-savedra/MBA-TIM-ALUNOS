from __future__ import annotations

from django.conf import settings
from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.permissions import HasCapability
from apps.integrations.models import McpAuditLog, McpSettings, PowerBiReport
from apps.integrations.powerbi import PowerBiClient, PowerBiError, PowerBiNotConfigured
from apps.integrations.serializers import (
    McpAuditLogSerializer,
    McpSettingsSerializer,
    PowerBiReportSerializer,
)
from apps.telemetry.models import MqttBrokerConfig, TelemetrySource
from apps.telemetry.mqtt_manager import manager as mqtt_manager
from apps.telemetry.serializers import MqttBrokerConfigSerializer


class PowerBiReportViewSet(viewsets.ModelViewSet):
    queryset = PowerBiReport.objects.all()
    serializer_class = PowerBiReportSerializer
    http_method_names = ["get", "post", "patch", "put", "delete", "head", "options"]

    def get_permissions(self):
        if self.action in {"create", "update", "partial_update", "destroy"}:
            self.required_capability = "admin.users"
        else:
            self.required_capability = "reports.view"
        return [IsAuthenticated(), HasCapability()]

    def get_queryset(self):
        qs = PowerBiReport.objects.all()
        if self.request.user.role == "admin":
            return qs
        return qs.filter(is_active=True)

    def list(self, request, *args, **kwargs):  # noqa: ANN002, ANN003
        reports = [
            report
            for report in self.get_queryset()
            if request.user.role == "admin" or report.is_visible_to(request.user.role)
        ]
        data = PowerBiReportSerializer(reports, many=True).data
        return Response({"count": len(data), "results": data})

    def retrieve(self, request, *args, **kwargs):  # noqa: ANN002, ANN003
        report = self.get_object()
        if request.user.role != "admin" and not report.is_visible_to(request.user.role):
            raise PermissionDenied("Seu perfil não tem acesso a este relatório.")
        return Response(self.get_serializer(report).data)

    @action(detail=True, methods=["post"], url_path="embed-token")
    def embed_token(self, request, pk=None):  # noqa: ANN001
        report = self.get_object()
        if request.user.role != "admin" and not report.is_visible_to(request.user.role):
            raise PermissionDenied("Seu perfil não tem acesso a este relatório.")
        if not report.is_active:
            return Response(
                {"detail": "Relatório indisponível.", "embed_url": None},
                status=status.HTTP_409_CONFLICT,
            )
        client = PowerBiClient()
        try:
            payload = client.get_embed_token(report)
        except PowerBiNotConfigured:
            return Response(
                {
                    "detail": "A integração com o Power BI não está configurada.",
                    "configured": False,
                },
                status=status.HTTP_503_SERVICE_UNAVAILABLE,
            )
        except PowerBiError:
            return Response(
                {
                    "detail": "Relatório indisponível no momento.",
                    "embed_url": (
                        f"https://app.powerbi.com/groups/{report.workspace_id}"
                        f"/reports/{report.report_id}"
                    ),
                },
                status=status.HTTP_502_BAD_GATEWAY,
            )
        return Response(
            {
                "embed_url": payload["embed_url"],
                "embed_token": payload["embed_token"],
                "expiration": payload["expiration"],
            }
        )


class McpSettingsView(APIView):
    permission_classes = [IsAuthenticated, HasCapability]
    required_capability = "admin.users"

    def get(self, request):  # noqa: ANN001
        settings_obj = McpSettings.get_solo()
        return Response(McpSettingsSerializer(settings_obj).data)

    def patch(self, request):  # noqa: ANN001
        settings_obj = McpSettings.get_solo()
        serializer = McpSettingsSerializer(settings_obj, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        serializer.save(updated_by=request.user)
        return Response(serializer.data)

    def post(self, request):  # noqa: ANN001
        return self.patch(request)


class McpAuditView(APIView):
    permission_classes = [IsAuthenticated, HasCapability]
    required_capability = "admin.users"

    def get(self, request):  # noqa: ANN001
        qs = McpAuditLog.objects.select_related("service_user").all()
        tool = request.query_params.get("tool")
        if tool:
            qs = qs.filter(tool=tool)
        result = request.query_params.get("result")
        if result:
            if result not in McpAuditLog.Result.values:
                raise ValidationError({"result": "Resultado inválido."})
            qs = qs.filter(result=result)
        return Response(
            {
                "count": qs.count(),
                "results": McpAuditLogSerializer(qs[:200], many=True).data,
            }
        )


class MqttBrokerSettingsView(APIView):
    permission_classes = [IsAuthenticated, HasCapability]
    required_capability = "admin.integrations"

    def get(self, request):  # noqa: ANN001
        config = MqttBrokerConfig.get_solo()
        return Response(MqttBrokerConfigSerializer(config).data)

    def patch(self, request):  # noqa: ANN001
        config = MqttBrokerConfig.get_solo()
        serializer = MqttBrokerConfigSerializer(config, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        serializer.save(updated_by=request.user)
        if config.enabled and settings.MQTT_WORKER_ENABLED:
            mqtt_manager.start()
        mqtt_manager.request_reconnect()
        return Response(serializer.data)

    def post(self, request):  # noqa: ANN001
        return self.patch(request)


class MqttBrokerStatusView(APIView):
    permission_classes = [IsAuthenticated, HasCapability]
    required_capability = "telemetry.view"

    def get(self, request):  # noqa: ANN001
        config = MqttBrokerConfig.get_solo()
        data = MqttBrokerConfigSerializer(config).data
        data["worker_running"] = mqtt_manager.running
        data["source_count"] = TelemetrySource.objects.filter(is_active=True).count()
        return Response(data)


class MqttBrokerTestView(APIView):
    permission_classes = [IsAuthenticated, HasCapability]
    required_capability = "admin.integrations"

    def post(self, request):  # noqa: ANN001
        config = MqttBrokerConfig.get_solo()
        if not config.url:
            raise ValidationError({"url": "Informe a URL do broker MQTT."})
        if settings.MQTT_WORKER_ENABLED:
            mqtt_manager.start()
        mqtt_manager.request_reconnect()
        return Response(
            {
                "detail": "Conexão solicitada. Acompanhe o status abaixo.",
                "worker_running": mqtt_manager.running,
            },
            status=status.HTTP_202_ACCEPTED,
        )
