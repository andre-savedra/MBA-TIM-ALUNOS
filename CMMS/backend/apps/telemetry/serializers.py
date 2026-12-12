from __future__ import annotations

from rest_framework import serializers

from apps.telemetry.models import MqttBrokerConfig, TelemetryMessage, TelemetrySource


class TelemetrySourceSerializer(serializers.ModelSerializer):
    asset_name = serializers.CharField(source="asset.name", read_only=True)
    asset_code = serializers.CharField(source="asset.code", read_only=True)
    asset_path = serializers.CharField(source="asset.path", read_only=True)
    line_name = serializers.CharField(source="asset.line.name", read_only=True)
    plant_unit_name = serializers.CharField(source="asset.plant_unit.name", read_only=True)
    last_message_at = serializers.SerializerMethodField()
    connected = serializers.SerializerMethodField()
    expected_variables = serializers.JSONField()

    class Meta:
        model = TelemetrySource
        fields = (
            "id",
            "asset",
            "asset_name",
            "asset_code",
            "asset_path",
            "line_name",
            "plant_unit_name",
            "topic",
            "expected_variables",
            "inactivity_limit_minutes",
            "is_active",
            "description",
            "last_message_at",
            "connected",
            "created_at",
        )
        read_only_fields = ("id", "created_at", "last_message_at", "connected")

    def validate_expected_variables(self, value):
        if value in (None, ""):
            return []
        if not isinstance(value, list) or not all(isinstance(item, str) for item in value):
            raise serializers.ValidationError("Informe uma lista de nomes de variáveis.")
        return value

    def validate_asset(self, asset):  # noqa: ANN001
        if asset.is_archived:
            raise serializers.ValidationError("O ativo está arquivado.")
        return asset

    def _last_message_at(self, obj: TelemetrySource):  # noqa: ANN202
        if hasattr(obj, "last_message_at_annotated"):
            return obj.last_message_at_annotated
        return (
            TelemetryMessage.objects.filter(source=obj)
            .order_by("-received_at")
            .values_list("received_at", flat=True)
            .first()
        )

    def get_last_message_at(self, obj: TelemetrySource):  # noqa: ANN201
        value = self._last_message_at(obj)
        return value.isoformat() if value else None

    def get_connected(self, obj: TelemetrySource) -> bool:
        return obj.is_connected(last_message_at=self._last_message_at(obj))


class TelemetryMessageSerializer(serializers.ModelSerializer):
    source_name = serializers.CharField(source="source.asset.name", read_only=True, default=None)
    status_display = serializers.CharField(source="get_status_display", read_only=True)

    class Meta:
        model = TelemetryMessage
        fields = (
            "id",
            "source",
            "source_name",
            "topic",
            "received_at",
            "payload",
            "raw_payload",
            "status",
            "status_display",
            "error",
        )
        read_only_fields = fields


class AssetWithoutSourceSerializer(serializers.Serializer):
    id = serializers.UUIDField()
    name = serializers.CharField()
    code = serializers.CharField()
    path = serializers.CharField()
    line_name = serializers.CharField(source="line.name")
    plant_unit_name = serializers.CharField(source="plant_unit.name")


class MqttBrokerConfigSerializer(serializers.ModelSerializer):
    password = serializers.CharField(
        write_only=True, required=False, allow_blank=True, trim_whitespace=False
    )
    clear_password = serializers.BooleanField(write_only=True, required=False, default=False)
    has_password = serializers.BooleanField(read_only=True)
    active_sources = serializers.SerializerMethodField()
    subscribed_topics = serializers.SerializerMethodField()
    worker_running = serializers.SerializerMethodField()

    class Meta:
        model = MqttBrokerConfig
        fields = (
            "enabled",
            "url",
            "username",
            "password",
            "clear_password",
            "has_password",
            "client_id",
            "keepalive",
            "qos",
            "extra_topics",
            "verify_tls",
            "is_connected",
            "last_connected_at",
            "last_disconnected_at",
            "last_error",
            "last_message_at",
            "active_sources",
            "subscribed_topics",
            "worker_running",
            "updated_at",
        )
        read_only_fields = (
            "has_password",
            "is_connected",
            "last_connected_at",
            "last_disconnected_at",
            "last_error",
            "last_message_at",
            "active_sources",
            "subscribed_topics",
            "worker_running",
            "updated_at",
        )

    def get_active_sources(self, obj) -> int:  # noqa: ANN001, ARG002
        return TelemetrySource.objects.filter(is_active=True).count()

    def get_worker_running(self, obj) -> bool:  # noqa: ANN001, ARG002
        from apps.telemetry.mqtt_manager import manager

        return manager.running

    def get_subscribed_topics(self, obj) -> list[str]:  # noqa: ANN001
        from apps.telemetry.mqtt_manager import broker_topics

        return broker_topics()

    def validate_extra_topics(self, value):
        if value in (None, ""):
            return []
        if not isinstance(value, list) or not all(isinstance(item, str) for item in value):
            raise serializers.ValidationError("Informe uma lista de tópicos MQTT.")
        return list(dict.fromkeys(item.strip() for item in value if item.strip()))

    def validate(self, attrs):
        from apps.telemetry.mqtt_manager import parse_broker_url

        enabled = attrs.get("enabled", getattr(self.instance, "enabled", False))
        url = attrs.get("url", getattr(self.instance, "url", ""))
        if enabled:
            if not url:
                raise serializers.ValidationError({"url": "Informe a URL do broker MQTT."})
            try:
                parse_broker_url(url)
            except ValueError as exc:
                raise serializers.ValidationError({"url": str(exc)}) from exc
        return attrs

    def update(self, instance, validated_data):
        password = validated_data.pop("password", None)
        clear_password = validated_data.pop("clear_password", False)
        for field, value in validated_data.items():
            setattr(instance, field, value)
        if clear_password:
            instance.password = ""
        elif password:
            instance.password = password
        instance.save()
        return instance
