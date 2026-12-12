from __future__ import annotations

import pytest
from django.test import override_settings

from apps.telemetry.models import MqttBrokerConfig, TelemetryMessage
from apps.telemetry.mqtt_manager import (
    MqttBrokerManager,
    broker_topics,
    parse_broker_url,
    should_autostart,
)
from tests.factories import TelemetrySourceFactory

pytestmark = pytest.mark.django_db

SETTINGS = "/api/v1/integrations/mqtt/settings/"
STATUS = "/api/v1/integrations/mqtt/status/"
TEST = "/api/v1/integrations/mqtt/test/"


def test_parse_broker_url_websocket():
    endpoint = parse_broker_url("ws://broker.exemplo:80/mqtt")
    assert endpoint.host == "broker.exemplo"
    assert endpoint.port == 80
    assert endpoint.path == "/mqtt"
    assert endpoint.transport == "websockets"
    assert endpoint.tls is False


def test_parse_broker_url_wss_defaults():
    endpoint = parse_broker_url("wss://broker.example.com")
    assert endpoint.port == 443
    assert endpoint.path == "/mqtt"
    assert endpoint.tls is True


def test_parse_broker_url_tcp():
    endpoint = parse_broker_url("mqtt://broker.local:1884")
    assert endpoint.transport == "tcp"
    assert endpoint.port == 1884
    assert parse_broker_url("mqtts://broker.local").port == 8883


@pytest.mark.parametrize(
    "url",
    [
        "http://broker.local",
        "ws://",
        "ws://usuario:senha@broker.local/mqtt",
        "",
    ],
)
def test_parse_broker_url_invalida(url):
    with pytest.raises(ValueError):
        parse_broker_url(url)


def test_senha_criptografada_no_banco():
    config = MqttBrokerConfig.get_solo()
    config.password = "test-only-secret"
    config.save()
    config.refresh_from_db()
    assert "test-only-secret" not in config.password_encrypted
    assert config.password == "test-only-secret"
    assert config.has_password is True


@override_settings(MQTT_WORKER_ENABLED=False)
def test_admin_configura_broker_e_senha_nao_e_exposta(auth_client, admin):
    source = TelemetrySourceFactory(topic="senai/linha/compressor")
    client = auth_client(admin)
    response = client.patch(
        SETTINGS,
        {
            "enabled": True,
            "url": "ws://broker.exemplo:80/mqtt",
            "username": "usuario",
            "password": "test-only-password",
            "extra_topics": ["senai/#"],
            "client_id": "cmms-teste",
            "keepalive": 30,
            "qos": 1,
        },
        format="json",
    )
    assert response.status_code == 200, response.content
    body = response.json()
    assert body["enabled"] is True
    assert body["has_password"] is True
    assert "password" not in body
    assert "test-only-password" not in response.content.decode()
    assert source.topic in body["subscribed_topics"]

    config = MqttBrokerConfig.get_solo()
    assert "test-only-password" not in config.password_encrypted
    assert config.password == "test-only-password"


@override_settings(MQTT_WORKER_ENABLED=False)
def test_configuracao_exige_url_ao_habilitar(auth_client, admin):
    TelemetrySourceFactory()
    response = auth_client(admin).patch(
        SETTINGS, {"enabled": True, "extra_topics": ["x/#"]}, format="json"
    )
    assert response.status_code == 400
    assert "url" in response.json()


@override_settings(MQTT_WORKER_ENABLED=False)
def test_configuracao_comum_nao_acessa_settings(auth_client, analyst):
    assert auth_client(analyst).get(SETTINGS).status_code == 403


def test_status_disponivel_para_perfil_de_telemetria(auth_client, operator):
    response = auth_client(operator).get(STATUS)
    assert response.status_code == 200
    body = response.json()
    assert body["is_connected"] is False
    assert "worker_running" in body
    assert "password" not in body


@override_settings(MQTT_WORKER_ENABLED=False)
def test_testar_conexao_solicita_reconexao(auth_client, admin):
    config = MqttBrokerConfig.get_solo()
    config.enabled = True
    config.url = "ws://broker.local:80/mqtt"
    config.password = "x"
    config.save()
    response = auth_client(admin).post(TEST)
    assert response.status_code == 202
    assert "Conexão solicitada" in response.json()["detail"]


def test_topicos_agregam_fontes_e_extras():
    source = TelemetrySourceFactory(topic="fabrica/linha1/ativo")
    config = MqttBrokerConfig.get_solo()
    config.extra_topics = ["fabrica/#", "fabrica/linha1/ativo"]
    config.save()
    topics = broker_topics()
    assert topics.count("fabrica/linha1/ativo") == 1
    assert source.topic in topics
    assert "fabrica/#" in topics


def test_flush_persiste_mensagens_e_atualiza_status():
    source = TelemetrySourceFactory(topic="fabrica/linha/flush")
    manager = MqttBrokerManager()
    manager._queue.put((source.topic, b'{"temperatura": 70, "extra": true}'))
    manager._flush_messages()
    message = TelemetryMessage.objects.get(topic=source.topic)
    assert message.status == TelemetryMessage.Status.ACCEPTED
    assert message.payload["extra"] is True
    config = MqttBrokerConfig.get_solo()
    assert config.last_message_at is not None


def test_autostart_ignorado_em_testes():
    assert should_autostart() is False
