"""Rotas administrativas do MCP."""

from django.urls import path

from apps.integrations.views import McpAuditLogView, McpSettingsView, McpToolsView

urlpatterns = [
    path("settings/", McpSettingsView.as_view(), name="mcp-settings"),
    path("audit/", McpAuditLogView.as_view(), name="mcp-audit"),
    path("tools/", McpToolsView.as_view(), name="mcp-tools"),
]
