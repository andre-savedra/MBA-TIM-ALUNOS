"""Admin da telemetria."""

from django.contrib import admin

from apps.telemetry.models import TelemetryMessage, TelemetrySource


@admin.register(TelemetrySource)
class TelemetrySourceAdmin(admin.ModelAdmin):
    list_display = ["asset", "topic", "is_active", "last_message_at", "offline_after_seconds"]
    search_fields = ["asset__name", "asset__code", "topic"]
    list_filter = ["is_active"]


@admin.register(TelemetryMessage)
class TelemetryMessageAdmin(admin.ModelAdmin):
    list_display = ["topic", "source", "received_at", "status"]
    list_filter = ["status"]
    search_fields = ["topic"]
    readonly_fields = ["source", "topic", "payload", "raw_payload", "received_at", "status", "error"]

    def has_add_permission(self, request):
        return False
