"""Rotas administrativas da conexão MQTT."""

from django.urls import path

from apps.integrations.views import MqttSettingsView

urlpatterns = [
    path("settings/", MqttSettingsView.as_view(), name="mqtt-settings"),
]
