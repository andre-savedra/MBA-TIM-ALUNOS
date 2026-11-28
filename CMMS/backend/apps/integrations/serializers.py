"""Serializers das integrações."""

from __future__ import annotations

from rest_framework import serializers

from apps.accounts.models import Role
from apps.integrations.models import McpAuditLog, McpSettings, MqttSettings, PowerBiReport
from apps.telemetry.ingest import parse_broker_url


class PowerBiReportSerializer(serializers.ModelSerializer):
    allowed_roles = serializers.ListField(
        child=serializers.ChoiceField(choices=Role.choices), required=False, default=list
    )
    is_active = serializers.BooleanField(default=True)

    class Meta:
        model = PowerBiReport
        fields = (
            "id",
            "name",
            "workspace_id",
            "report_id",
            "allowed_roles",
            "is_active",
            "created_at",
            "updated_at",
        )
        read_only_fields = ("id", "created_at", "updated_at")

    def validate(self, attrs):
        for field in ("workspace_id", "report_id"):
            value = attrs.get(field) or getattr(self.instance, field, "")
            if not str(value).strip():
                raise serializers.ValidationError({field: "Este campo é obrigatório."})
        attrs["workspace_id"] = str(
            attrs.get("workspace_id") or getattr(self.instance, "workspace_id", "")
        ).strip()
        attrs["report_id"] = str(
            attrs.get("report_id") or getattr(self.instance, "report_id", "")
        ).strip()
        return attrs


class McpSettingsSerializer(serializers.ModelSerializer):
    service_user_name = serializers.CharField(
        source="service_user.full_name", read_only=True, default=None
    )
    service_user_email = serializers.CharField(
        source="service_user.email", read_only=True, default=None
    )

    class Meta:
        model = McpSettings
        fields = (
            "enabled",
            "write_enabled",
            "service_user",
            "service_user_name",
            "service_user_email",
            "updated_at",
        )
        read_only_fields = ("updated_at",)

    def validate(self, attrs):
        enabled = attrs.get("enabled", getattr(self.instance, "enabled", False))
        service_user = attrs.get("service_user", getattr(self.instance, "service_user", None))
        if enabled and service_user is None:
            raise serializers.ValidationError(
                {"service_user": "Defina o usuário de serviço antes de habilitar o MCP."}
            )
        if enabled and service_user is not None and not service_user.is_active:
            raise serializers.ValidationError(
                {"service_user": "O usuário de serviço está desativado."}
            )
        return attrs


class McpAuditLogSerializer(serializers.ModelSerializer):
    service_user_email = serializers.CharField(
        source="service_user.email", read_only=True, default=None
    )

    class Meta:
        model = McpAuditLog
        fields = (
            "id",
            "tool",
            "params",
            "service_user_email",
            "success",
            "detail",
            "created_at",
        )


class MqttSettingsSerializer(serializers.ModelSerializer):
    """Configuração do broker; a senha é apenas de escrita e nunca retorna."""

    password = serializers.CharField(
        write_only=True, required=False, allow_blank=True, trim_whitespace=False
    )
    has_password = serializers.BooleanField(read_only=True)
    connection_status = serializers.CharField(read_only=True)

    class Meta:
        model = MqttSettings
        fields = (
            "enabled",
            "broker_url",
            "username",
            "password",
            "has_password",
            "topic_filter",
            "qos",
            "connection_status",
            "last_error",
            "last_connected_at",
            "last_message_at",
            "updated_at",
        )
        read_only_fields = (
            "has_password",
            "connection_status",
            "last_error",
            "last_connected_at",
            "last_message_at",
            "updated_at",
        )

    def validate_broker_url(self, value: str) -> str:
        value = (value or "").strip()
        if not value:
            return ""
        try:
            parse_broker_url(value)
        except ValueError as exc:
            raise serializers.ValidationError(str(exc)) from exc
        return value

    def validate_topic_filter(self, value: str) -> str:
        return (value or "").strip() or "#"

    def validate(self, attrs):
        instance = self.instance
        enabled = attrs.get("enabled", getattr(instance, "enabled", False))
        broker_url = attrs.get("broker_url", getattr(instance, "broker_url", ""))
        if enabled and not (broker_url or "").strip():
            raise serializers.ValidationError(
                {"broker_url": "Informe a URL do broker para habilitar a conexão."}
            )
        return attrs

    def update(self, instance, validated_data):
        password = validated_data.pop("password", None)
        instance = super().update(instance, validated_data)
        if password:
            instance.password = password
        # Ao salvar, a configuração é reavaliada pelo supervisor: limpa o erro anterior.
        instance.last_error = ""
        instance.save(update_fields=["password", "last_error"])
        return instance
