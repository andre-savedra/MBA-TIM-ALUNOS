from __future__ import annotations

from django.contrib import admin

from apps.integrations.models import McpAuditLog, McpSettings, PowerBiReport


@admin.register(PowerBiReport)
class PowerBiReportAdmin(admin.ModelAdmin):
    list_display = ("name", "workspace_id", "report_id", "is_active")
    list_filter = ("is_active",)
    search_fields = ("name", "report_id", "workspace_id")


@admin.register(McpSettings)
class McpSettingsAdmin(admin.ModelAdmin):
    list_display = ("enabled", "write_enabled", "service_user", "updated_at")


@admin.register(McpAuditLog)
class McpAuditLogAdmin(admin.ModelAdmin):
    list_display = ("tool", "result", "service_user", "created_at")
    list_filter = ("result", "tool")
    readonly_fields = (
        "tool",
        "params",
        "service_user",
        "result",
        "detail",
        "duration_ms",
        "created_at",
    )
