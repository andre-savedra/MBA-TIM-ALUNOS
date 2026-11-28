"""Testes do supervisor MQTT (configuração no banco, sem broker real)."""

from __future__ import annotations

import pytest

from apps.integrations.models import MqttSettings
from apps.telemetry import supervisor


class FakeIngestor:
    instances: list[FakeIngestor] = []

    def __init__(self, **kwargs):
        self.kwargs = kwargs
        self.started = False
        self.stopped = False
        self.flushed = 0
        FakeIngestor.instances.append(self)

    def start(self) -> None:
        self.started = True

    def stop(self) -> None:
        self.stopped = True

    def flush(self) -> None:
        self.flushed += 1


class FailingIngestor(FakeIngestor):
    def start(self) -> None:
        raise ConnectionError("broker recusou a conexão")


def config(**overrides) -> supervisor.SupervisorConfig:
    base = {
        "enabled": True,
        "broker_url": "ws://20.25.177.183:80/mqtt",
        "username": "cmms",
        "password": "segredo",
        "topic_filter": "cmms/#",
        "qos": 1,
    }
    base.update(overrides)
    return supervisor.SupervisorConfig(**base)


@pytest.fixture(autouse=True)
def clean_instances():
    FakeIngestor.instances = []
    yield
    FakeIngestor.instances = []


@pytest.mark.parametrize(
    ("argv", "env", "expected"),
    [
        (["pytest"], {}, False),
        (["manage.py", "test"], {}, False),
        (["manage.py", "migrate"], {}, False),
        (["manage.py", "check"], {}, False),
        (["manage.py", "runserver"], {}, False),
        (["manage.py", "runserver"], {"RUN_MAIN": "true"}, True),
        (["manage.py", "runserver", "--noreload"], {}, True),
        (["uvicorn", "config.asgi:application"], {}, True),
    ],
)
def test_should_start_background_supervisor(argv, env, expected):
    assert supervisor.should_start_background_supervisor(argv, env) is expected


@pytest.mark.django_db
def test_apply_disabled_does_not_connect():
    settings_obj = MqttSettings.load()
    settings_obj.enabled = False
    settings_obj.save(update_fields=["enabled"])

    instance = supervisor.MqttSupervisor(ingestor_factory=FakeIngestor)
    instance.apply(config(enabled=False))

    assert FakeIngestor.instances == []


def _persist_config(config_obj: supervisor.SupervisorConfig) -> None:
    MqttSettings.objects.update_or_create(
        pk=1,
        defaults={
            "enabled": config_obj.enabled,
            "broker_url": config_obj.broker_url,
            "username": config_obj.username,
            "password": config_obj.password,
            "topic_filter": config_obj.topic_filter,
            "qos": config_obj.qos,
        },
    )


@pytest.mark.django_db
def test_apply_builds_websocket_ingestor_with_saved_config():
    current = config()
    _persist_config(current)

    instance = supervisor.MqttSupervisor(ingestor_factory=FakeIngestor)
    instance.apply(current)

    assert len(FakeIngestor.instances) == 1
    built = FakeIngestor.instances[0]
    assert built.started is True
    assert built.kwargs["host"] == "20.25.177.183"
    assert built.kwargs["port"] == 80
    assert built.kwargs["transport"] == "websockets"
    assert built.kwargs["ws_path"] == "/mqtt"
    assert built.kwargs["topic_filter"] == "cmms/#"
    assert built.kwargs["username"] == "cmms"
    assert built.kwargs["qos"] == 1

    saved = MqttSettings.load()
    assert saved.last_connected_at is not None
    assert saved.last_error == ""
    assert saved.connection_status == "conectado"


@pytest.mark.django_db
def test_apply_reconnects_when_config_changes():
    MqttSettings.load()
    instance = supervisor.MqttSupervisor(ingestor_factory=FakeIngestor)

    instance.apply(config())
    first = FakeIngestor.instances[0]

    instance.apply(config(broker_url="ws://outro-host:9001/mqtt"))

    assert len(FakeIngestor.instances) == 2
    assert first.stopped is True
    assert FakeIngestor.instances[1].kwargs["host"] == "outro-host"


@pytest.mark.django_db
def test_apply_records_connection_error():
    current = config()
    _persist_config(current)
    instance = supervisor.MqttSupervisor(ingestor_factory=FailingIngestor)

    instance.apply(current)

    saved = MqttSettings.load()
    assert "broker recusou" in saved.last_error
    assert saved.connection_status == "erro"


@pytest.mark.django_db
def test_tick_reapplies_only_when_configuration_changes(monkeypatch):
    MqttSettings.load()
    instance = supervisor.MqttSupervisor(ingestor_factory=FakeIngestor)

    current = {"value": config()}
    monkeypatch.setattr(supervisor, "load_config", lambda: current["value"])

    instance.tick()
    instance.tick()
    assert len(FakeIngestor.instances) == 1

    current["value"] = config(topic_filter="cmms/uf1/#")
    instance.tick()
    assert len(FakeIngestor.instances) == 2
    assert FakeIngestor.instances[1].kwargs["topic_filter"] == "cmms/uf1/#"


@pytest.mark.django_db
def test_tick_flushes_buffered_messages(monkeypatch):
    MqttSettings.load()
    instance = supervisor.MqttSupervisor(ingestor_factory=FakeIngestor)
    current = {"value": config()}
    monkeypatch.setattr(supervisor, "load_config", lambda: current["value"])

    instance.tick()
    instance.tick()

    assert FakeIngestor.instances[0].flushed == 1


@pytest.mark.django_db
def test_tick_retries_failed_connection(monkeypatch):
    current = config()
    _persist_config(current)
    instance = supervisor.MqttSupervisor(ingestor_factory=FailingIngestor, retry_delay=0)

    monkeypatch.setattr(supervisor, "load_config", lambda: current)

    instance.tick()
    assert MqttSettings.load().connection_status == "erro"

    instance.tick()
    assert len(FailingIngestor.instances) == 2


@pytest.mark.django_db
def test_store_and_track_updates_last_message(monkeypatch):
    saved = MqttSettings.load()
    assert saved.last_message_at is None

    class FakeMessage:
        id = 1

    monkeypatch.setattr(supervisor, "store_message", lambda **kwargs: FakeMessage())

    supervisor._store_and_track("cmms/a/b", "{}")

    saved.refresh_from_db()
    assert saved.last_message_at is not None
