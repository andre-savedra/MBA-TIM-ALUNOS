"""Testes da ingestão MQTT (cliente simulado, sem broker real)."""

from __future__ import annotations

import pytest
from django.core.management import call_command

from apps.telemetry import ingest


class FakeMessage:
    def __init__(self, topic: str, payload: bytes):
        self.topic = topic
        self.payload = payload


class FakeClient:
    def __init__(self, fail_connections: int = 0):
        self.fail_connections = fail_connections
        self.subscribed: list[tuple[str, int]] = []
        self.connected: list[tuple[str, int]] = []
        self.on_connect = None
        self.on_message = None
        self.on_disconnect = None
        self.looped = 0
        self.started = False
        self.stopped = False
        self.disconnected = False
        self.username: tuple[str, str] | None = None

    def connect(self, host, port, keepalive=60):
        if len(self.connected) < self.fail_connections:
            self.connected.append((host, port))
            raise ConnectionError("broker indisponível")
        self.connected.append((host, port))

    def subscribe(self, topic, qos=0):
        self.subscribed.append((topic, qos))

    def loop(self, timeout=1.0):
        self.looped += 1

    def loop_forever(self):
        self.looped += 1

    def loop_start(self):
        self.started = True

    def loop_stop(self):
        self.stopped = True

    def disconnect(self):
        self.disconnected = True

    def username_pw_set(self, username, password=None):
        self.username = (username, password)


@pytest.fixture
def ingestor():
    client = FakeClient()
    stored: list[tuple[str, str]] = []

    def store(*, topic, raw):
        stored.append((topic, raw))

    instance = ingest.MqttIngestor(
        host="broker.teste",
        port=1883,
        topic_filter="cmms/#",
        client=client,
        batch_size=2,
        store=store,
    )
    return instance, client, stored


@pytest.mark.django_db
def test_on_connect_subscribes_to_filter(ingestor):
    instance, client, _ = ingestor
    instance.on_connect(client, None, {}, 0)
    assert client.subscribed == [("cmms/#", 0)]


@pytest.mark.django_db
def test_on_message_flushes_batch(ingestor):
    instance, client, stored = ingestor

    instance.on_message(client, None, FakeMessage("cmms/a/b", b'{"temperatura": 20}'))
    assert stored == []

    instance.on_message(client, None, FakeMessage("cmms/a/c", b'{"temperatura": 21}'))
    assert len(stored) == 2
    assert stored[0][0] == "cmms/a/b"
    assert "temperatura" in stored[0][1]


@pytest.mark.django_db
def test_flush_continues_after_failure():
    client = FakeClient()
    calls: list[str] = []

    def flaky(*, topic, raw):
        calls.append(topic)
        if len(calls) == 1:
            raise ValueError("payload ruim")

    instance = ingest.MqttIngestor(
        host="broker.teste", port=1883, client=client, batch_size=2, store=flaky
    )
    instance.on_message(client, None, FakeMessage("cmms/a/1", b"x"))
    instance.on_message(client, None, FakeMessage("cmms/a/2", b"y"))

    assert calls == ["cmms/a/1", "cmms/a/2"]


@pytest.mark.django_db
def test_connect_with_retry_uses_backoff(monkeypatch):
    client = FakeClient(fail_connections=2)
    instance = ingest.MqttIngestor(
        host="broker.teste",
        port=1883,
        client=client,
        max_connect_attempts=3,
        store=lambda **_: None,
    )

    delays: list[float] = []
    monkeypatch.setattr(ingest.time, "sleep", lambda seconds: delays.append(seconds))

    instance.connect_with_retry()

    assert delays == [1.0, 2.0]
    assert len(client.connected) == 3


@pytest.mark.django_db
def test_start_and_stop_manage_network_loop(ingestor):
    instance, client, _ = ingestor

    instance.start()
    assert client.started is True

    instance.stop()
    assert client.stopped is True
    assert client.disconnected is True


@pytest.mark.django_db
def test_run_once_loops_and_flushes():
    client = FakeClient()
    instance = ingest.MqttIngestor(
        host="broker.teste", port=1883, client=client, store=lambda **_: None
    )

    instance.run(once=True)

    assert client.looped == 1
    assert client.connected == [("broker.teste", 1883)]


@pytest.mark.django_db
def test_username_is_applied_before_connect():
    client = FakeClient()
    instance = ingest.MqttIngestor(
        host="broker.teste",
        port=1883,
        username="cmms",
        password="segredo",
        client=client,
        store=lambda **_: None,
    )

    instance.connect_with_retry()

    assert client.username == ("cmms", "segredo")


def test_parse_broker_url_supports_websocket():
    broker = ingest.parse_broker_url("ws://20.25.177.183:80/mqtt")
    assert broker.host == "20.25.177.183"
    assert broker.port == 80
    assert broker.transport == "websockets"
    assert broker.ws_path == "/mqtt"
    assert broker.tls is False


def test_parse_broker_url_secure_and_tcp():
    secure = ingest.parse_broker_url("wss://broker.exemplo.com/mqtt")
    assert secure.port == 443
    assert secure.tls is True

    tcp = ingest.parse_broker_url("mqtt://broker.exemplo.com")
    assert tcp.port == 1883
    assert tcp.transport == "tcp"
    assert tcp.ws_path is None


def test_parse_broker_url_rejects_invalid_scheme():
    with pytest.raises(ValueError):
        ingest.parse_broker_url("http://broker/mqtt")
    with pytest.raises(ValueError):
        ingest.parse_broker_url("")


@pytest.mark.django_db
def test_command_runs_supervisor(monkeypatch):
    called: dict[str, object] = {}

    def fake_run(interval: float = 2.0):
        called["interval"] = interval

    monkeypatch.setattr(
        "apps.telemetry.management.commands.ingest_mqtt.run_supervisor_forever", fake_run
    )
    call_command("ingest_mqtt", interval=1.5)

    assert called["interval"] == 1.5
