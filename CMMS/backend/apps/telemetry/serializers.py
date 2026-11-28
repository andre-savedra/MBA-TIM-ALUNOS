"""Serializers de telemetria."""

from __future__ import annotations

from rest_framework import serializers

from apps.telemetry.models import TelemetryMessage, TelemetrySource
from apps.telemetry.services import flatten_payload


class TelemetrySourceSerializer(serializers.ModelSerializer):
    is_active = serializers.BooleanField(default=True)
    variables = serializers.ListField(
        child=serializers.CharField(max_length=120), required=False, default=list
    )
    asset_name = serializers.CharField(source="asset.name", read_only=True)
    asset_code = serializers.CharField(source="asset.code", read_only=True)
    line_name = serializers.CharField(source="asset.line.name", read_only=True)
    plant_unit_name = serializers.CharField(
        source="asset.line.department.plant_unit.name", read_only=True
    )
    is_offline = serializers.BooleanField(read_only=True)
    communication_status = serializers.CharField(read_only=True)

    class Meta:
        model = TelemetrySource
        fields = (
            "id",
            "asset",
            "asset_name",
            "asset_code",
            "line_name",
            "plant_unit_name",
            "topic",
            "variables",
            "is_active",
            "offline_after_seconds",
            "last_message_at",
            "is_offline",
            "communication_status",
            "created_at",
        )
        read_only_fields = ("id", "last_message_at", "created_at", "is_offline",
                            "communication_status")


class TelemetryMessageSerializer(serializers.ModelSerializer):
    flat = serializers.SerializerMethodField()

    class Meta:
        model = TelemetryMessage
        fields = ("id", "topic", "payload", "raw_payload", "received_at", "status", "error", "flat")

    def get_flat(self, obj) -> dict:
        return flatten_payload(obj.payload) if obj.payload is not None else {}


class TelemetryMessagePreviewSerializer(serializers.ModelSerializer):
    class Meta:
        model = TelemetryMessage
        fields = ("id", "received_at", "status", "error")
