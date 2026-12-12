from __future__ import annotations

from django.contrib import admin

from apps.telemetry.models import MqttBrokerConfig, TelemetryMessage, TelemetrySource


@admin.register(TelemetrySource)
class TelemetrySourceAdmin(admin.ModelAdmin):
    list_display = ("asset", "topic", "is_active", "inactivity_limit_minutes", "created_at")
    list_filter = ("is_active",)
    search_fields = ("asset__name", "asset__code", "topic")


@admin.register(TelemetryMessage)
class TelemetryMessageAdmin(admin.ModelAdmin):
    list_display = ("topic", "source", "received_at", "status", "error")
    list_filter = ("status",)
    search_fields = ("topic", "source__asset__name")
    readonly_fields = (
        "source",
        "topic",
        "received_at",
        "payload",
        "raw_payload",
        "status",
        "error",
    )


@admin.register(MqttBrokerConfig)
class MqttBrokerConfigAdmin(admin.ModelAdmin):
    list_display = ("enabled", "url", "username", "is_connected", "last_connected_at", "last_error")
    readonly_fields = (
        "password_encrypted",
        "is_connected",
        "last_connected_at",
        "last_disconnected_at",
        "last_error",
        "last_message_at",
        "updated_at",
    )
