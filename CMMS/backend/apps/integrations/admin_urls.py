from __future__ import annotations

from django.urls import path

from apps.integrations.views import (
    McpAuditView,
    McpSettingsView,
    MqttBrokerSettingsView,
    MqttBrokerStatusView,
    MqttBrokerTestView,
)

urlpatterns = [
    path("mcp/settings/", McpSettingsView.as_view(), name="mcp-settings"),
    path("mcp/audit/", McpAuditView.as_view(), name="mcp-audit"),
    path("mqtt/settings/", MqttBrokerSettingsView.as_view(), name="mqtt-settings"),
    path("mqtt/status/", MqttBrokerStatusView.as_view(), name="mqtt-status"),
    path("mqtt/test/", MqttBrokerTestView.as_view(), name="mqtt-test"),
]
