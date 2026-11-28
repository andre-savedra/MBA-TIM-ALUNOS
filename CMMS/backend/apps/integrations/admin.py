"""Admin das integrações."""

from django.contrib import admin

from apps.integrations.models import McpAuditLog, McpSettings, PowerBiReport


@admin.register(PowerBiReport)
class PowerBiReportAdmin(admin.ModelAdmin):
    list_display = ["name", "workspace_id", "report_id", "is_active"]
    list_filter = ["is_active"]
    search_fields = ["name", "workspace_id", "report_id"]


@admin.register(McpSettings)
class McpSettingsAdmin(admin.ModelAdmin):
    list_display = ["enabled", "write_enabled", "service_user", "updated_at"]

    def has_add_permission(self, request):
        return not McpSettings.objects.exists()

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(McpAuditLog)
class McpAuditLogAdmin(admin.ModelAdmin):
    list_display = ["tool", "service_user", "success", "created_at"]
    list_filter = ["tool", "success"]
    readonly_fields = ["tool", "params", "service_user", "success", "detail", "created_at"]

    def has_add_permission(self, request):
        return False
