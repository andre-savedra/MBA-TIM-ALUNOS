"""Testes da configuração MQTT exposta ao ADMIN."""

from __future__ import annotations

import pytest

from apps.integrations.models import MqttSettings

pytestmark = pytest.mark.django_db


def test_default_settings(admin_client):
    response = admin_client.get("/api/v1/mqtt/settings/")
    assert response.status_code == 200
    assert response.data["enabled"] is False
    assert response.data["connection_status"] == "desabilitado"
    assert response.data["has_password"] is False


def test_only_admin_can_access(analyst_client, operator_client):
    assert analyst_client.get("/api/v1/mqtt/settings/").status_code == 403
    assert operator_client.get("/api/v1/mqtt/settings/").status_code == 403
    assert (
        operator_client.patch(
            "/api/v1/mqtt/settings/", {"broker_url": "ws://host:80/mqtt"}, format="json"
        ).status_code
        == 403
    )


def test_enable_requires_broker_url(admin_client):
    response = admin_client.patch(
        "/api/v1/mqtt/settings/", {"enabled": True}, format="json"
    )
    assert response.status_code == 400
    assert "broker_url" in response.data


def test_invalid_scheme_is_rejected(admin_client):
    response = admin_client.patch(
        "/api/v1/mqtt/settings/",
        {"enabled": True, "broker_url": "http://host/mqtt"},
        format="json",
    )
    assert response.status_code == 400
    assert "broker_url" in response.data


def test_save_websocket_settings_and_hide_password(admin_client):
    response = admin_client.patch(
        "/api/v1/mqtt/settings/",
        {
            "enabled": True,
            "broker_url": "ws://20.25.177.183:80/mqtt",
            "username": "cmms",
            "password": "segredo-super-secreto",
            "topic_filter": "cmms/#",
            "qos": 1,
        },
        format="json",
    )
    assert response.status_code == 200, response.data
    assert response.data["enabled"] is True
    assert response.data["has_password"] is True
    assert "segredo-super-secreto" not in str(response.data)
    assert "password" not in response.data

    stored = MqttSettings.load()
    assert stored.password == "segredo-super-secreto"
    assert stored.qos == 1

    listing = admin_client.get("/api/v1/mqtt/settings/")
    assert "segredo-super-secreto" not in str(listing.data)


def test_blank_password_keeps_previous_value(admin_client):
    admin_client.patch(
        "/api/v1/mqtt/settings/",
        {
            "enabled": True,
            "broker_url": "ws://host:80/mqtt",
            "password": "senha-antiga",
        },
        format="json",
    )
    admin_client.patch(
        "/api/v1/mqtt/settings/",
        {"enabled": True, "topic_filter": "cmms/uf1/#", "password": ""},
        format="json",
    )

    stored = MqttSettings.load()
    assert stored.password == "senha-antiga"
    assert stored.topic_filter == "cmms/uf1/#"


def test_disable_clears_error(admin_client):
    MqttSettings.objects.update_or_create(
        pk=1,
        defaults={
            "enabled": True,
            "broker_url": "ws://host:80/mqtt",
            "last_error": "falha anterior",
        },
    )
    response = admin_client.patch(
        "/api/v1/mqtt/settings/", {"enabled": False}, format="json"
    )
    assert response.status_code == 200
    assert response.data["enabled"] is False
    assert MqttSettings.load().last_error == ""
