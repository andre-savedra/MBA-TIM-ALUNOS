from __future__ import annotations

from django.contrib.auth import get_user_model
from rest_framework import serializers

from apps.integrations.models import McpAuditLog, McpSettings, PowerBiReport

User = get_user_model()


class PowerBiReportSerializer(serializers.ModelSerializer):
    authorized_roles = serializers.ListField(
        child=serializers.ChoiceField(
            choices=["admin", "manutencao", "operador", "analista_manutencao"]
        ),
        allow_empty=False,
    )

    class Meta:
        model = PowerBiReport
        fields = (
            "id",
            "name",
            "workspace_id",
            "report_id",
            "authorized_roles",
            "is_active",
            "created_at",
            "updated_at",
        )
        read_only_fields = ("id", "created_at", "updated_at")

    def validate_report_id(self, value: str) -> str:
        if not value.strip():
            raise serializers.ValidationError("O identificador do relatório é obrigatório.")
        return value.strip()


class McpSettingsSerializer(serializers.ModelSerializer):
    service_user_email = serializers.EmailField(
        source="service_user.email", read_only=True, default=None
    )
    service_user_name = serializers.CharField(
        source="service_user.display_name", read_only=True, default=None
    )
    available_service_users = serializers.SerializerMethodField()

    class Meta:
        model = McpSettings
        fields = (
            "enabled",
            "write_enabled",
            "service_user",
            "service_user_email",
            "service_user_name",
            "available_service_users",
            "updated_at",
        )
        read_only_fields = ("updated_at",)

    def get_available_service_users(self, obj) -> list[dict]:  # noqa: ANN001, ARG002
        users = User.objects.filter(is_active=True).order_by("email")
        return [
            {
                "id": str(user.pk),
                "email": user.email,
                "display_name": user.display_name,
                "role": user.role,
                "is_service_account": user.is_service_account,
            }
            for user in users
        ]

    def validate(self, attrs):
        enabled = attrs.get("enabled", getattr(self.instance, "enabled", False))
        service_user = attrs.get("service_user", getattr(self.instance, "service_user", None))
        if enabled:
            if service_user is None:
                raise serializers.ValidationError(
                    {"service_user": "Configure um usuário de serviço antes de habilitar o MCP."}
                )
            if not service_user.is_active:
                raise serializers.ValidationError(
                    {"service_user": "O usuário de serviço está inativo."}
                )
            if not service_user.is_service_account:
                raise serializers.ValidationError(
                    {"service_user": "O usuário informado não é um usuário de serviço dedicado."}
                )
        return attrs


class McpAuditLogSerializer(serializers.ModelSerializer):
    service_user_email = serializers.EmailField(
        source="service_user.email", read_only=True, default=None
    )

    class Meta:
        model = McpAuditLog
        fields = (
            "id",
            "tool",
            "params",
            "service_user",
            "service_user_email",
            "result",
            "detail",
            "duration_ms",
            "created_at",
        )
        read_only_fields = fields
