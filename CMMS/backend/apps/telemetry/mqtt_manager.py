"""Conexão MQTT persistente gerenciada pelo backend.

A conexão roda em uma thread própria do processo web e é reconstruída quando a
configuração do broker ou os tópicos dos ativos mudam. Funciona sem o frontend
aberto e persiste as mensagens recebidas em `TelemetryMessage`.
"""

from __future__ import annotations

import logging
import os
import queue
import sys
import threading
import time
from dataclasses import dataclass
from urllib.parse import urlparse

from django.conf import settings
from django.db import OperationalError, ProgrammingError, close_old_connections
from django.utils import timezone

from apps.telemetry.models import MqttBrokerConfig, TelemetrySource
from apps.telemetry.services import ingest_messages

logger = logging.getLogger(__name__)

SERVER_COMMANDS = {"runserver", "uvicorn", "gunicorn", "daphne", "hypercorn"}

SKIP_COMMANDS = {
    "makemigrations",
    "migrate",
    "test",
    "collectstatic",
    "shell",
    "seed_demo",
    "ingest_mqtt",
    "ingest_sample",
    "mqtt_worker",
    "pytest",
    "createsuperuser",
    "check",
    "showmigrations",
    "loaddata",
    "dumpdata",
}


@dataclass(frozen=True)
class BrokerEndpoint:
    scheme: str
    host: str
    port: int
    path: str
    transport: str
    tls: bool


def parse_broker_url(url: str) -> BrokerEndpoint:
    """Aceita ws/wss (WebSocket) e mqtt/mqtts (TCP), com host e porta opcional."""

    raw = (url or "").strip()
    if not raw:
        raise ValueError("Informe a URL do broker MQTT.")
    parsed = urlparse(raw)
    scheme = (parsed.scheme or "").lower()
    if scheme not in {"ws", "wss", "mqtt", "mqtts"}:
        raise ValueError(
            "URL inválida. Use ws://, wss://, mqtt:// ou mqtts:// (ex.: ws://host:80/mqtt)."
        )
    if not parsed.hostname:
        raise ValueError("A URL do broker não possui host.")
    if parsed.username or parsed.password:
        raise ValueError("Informe usuário e senha em campos separados, não na URL.")
    if scheme in {"ws", "wss"}:
        port = parsed.port or (443 if scheme == "wss" else 80)
        path = parsed.path or "/mqtt"
        if parsed.query:
            path = f"{path}?{parsed.query}"
        return BrokerEndpoint(
            scheme=scheme,
            host=parsed.hostname,
            port=port,
            path=path,
            transport="websockets",
            tls=scheme == "wss",
        )
    port = parsed.port or (8883 if scheme == "mqtts" else 1883)
    return BrokerEndpoint(
        scheme=scheme,
        host=parsed.hostname,
        port=port,
        path="",
        transport="tcp",
        tls=scheme == "mqtts",
    )


def broker_topics() -> list[str]:
    """Tópicos das fontes ativas mais os tópicos extras da configuração."""

    topics = list(TelemetrySource.objects.filter(is_active=True).values_list("topic", flat=True))
    try:
        config = MqttBrokerConfig.get_solo()
        topics.extend(config.extra_topics or [])
    except (OperationalError, ProgrammingError):
        pass
    return list(dict.fromkeys(topic for topic in topics if topic))


def _reason_ok(reason_code) -> bool:  # noqa: ANN001
    failure = getattr(reason_code, "is_failure", None)
    if failure is not None:
        return not failure
    return int(reason_code) == 0


def _fingerprint(config: MqttBrokerConfig, topics: list[str]) -> tuple:
    return (
        config.enabled,
        config.url,
        config.username,
        config.password_encrypted,
        config.client_id,
        config.keepalive,
        config.qos,
        config.verify_tls,
        tuple(sorted(topics)),
    )


class MqttBrokerManager:
    """Singleton que mantém a conexão e a gravação em lote das mensagens."""

    def __init__(self) -> None:
        self._thread: threading.Thread | None = None
        self._stop = threading.Event()
        self._reload = threading.Event()
        self._lock = threading.Lock()
        self._client = None
        self._queue: queue.Queue[tuple[str, bytes]] = queue.Queue()
        self._connected = threading.Event()
        self._current_topics: list[str] = []
        self._last_fingerprint: tuple | None = None

    @property
    def running(self) -> bool:
        return bool(self._thread and self._thread.is_alive())

    def start(self) -> None:
        with self._lock:
            if self.running:
                return
            self._stop.clear()
            self._reload.clear()
            self._thread = threading.Thread(
                target=self._run,
                name="cmms-mqtt-manager",
                daemon=True,
            )
            self._thread.start()
            logger.info("Worker MQTT iniciado.")

    def stop(self) -> None:
        self._stop.set()
        self._reload.set()
        client = self._client
        if client is not None:
            try:
                client.disconnect()
                client.loop_stop()
            except Exception:  # noqa: BLE001
                pass
        thread = self._thread
        if thread and thread.is_alive():
            thread.join(timeout=5)
        self._thread = None
        logger.info("Worker MQTT encerrado.")

    def request_reconnect(self) -> None:
        self._reload.set()

    # ------------------------------------------------------------------ loop
    def _run(self) -> None:
        backoff = 2
        while not self._stop.is_set():
            close_old_connections()
            config = self._load_config()
            if config is None or not config.enabled:
                self._update_status(is_connected=False, last_error="")
                self._wait(2)
                continue
            topics = broker_topics()
            fingerprint = _fingerprint(config, topics)
            try:
                self._reload.clear()
                self._last_fingerprint = fingerprint
                self._run_connection(config, topics)
                backoff = 2
            except Exception as exc:  # noqa: BLE001
                message = _safe_error(exc)
                logger.warning("Falha na conexão MQTT: %s", message)
                self._update_status(is_connected=False, last_error=message)
                self._wait(backoff)
                backoff = min(backoff * 2, 60)
            finally:
                self._connected.clear()
                self._client = None
                self._update_status(is_connected=False)
                close_old_connections()

    def _run_connection(self, config: MqttBrokerConfig, topics: list[str]) -> None:
        try:
            import paho.mqtt.client as mqtt
        except ImportError as exc:  # pragma: no cover
            raise RuntimeError("paho-mqtt não está instalado.") from exc

        endpoint = parse_broker_url(config.url)
        client = mqtt.Client(
            mqtt.CallbackAPIVersion.VERSION2,
            client_id=config.client_id or "cmms-senai-web",
            transport=endpoint.transport,
            protocol=mqtt.MQTTv311,
            reconnect_on_failure=True,
        )
        if endpoint.transport == "websockets":
            client.ws_set_options(path=endpoint.path)
        if config.username:
            password = config.password
            if config.has_password and not password:
                raise RuntimeError(
                    "Não foi possível descriptografar a senha MQTT. "
                    "Salve a senha novamente na tela de configuração."
                )
            client.username_pw_set(config.username, password or None)
        if endpoint.tls:
            client.tls_set()
            if not config.verify_tls:
                client.tls_insecure_set(True)

        def on_connect(client_, userdata, flags, reason_code, properties=None):  # noqa: ANN001, ARG001
            if _reason_ok(reason_code):
                active_topics = broker_topics() or topics
                for topic in active_topics:
                    client_.subscribe(topic, qos=config.qos)
                self._connected.set()
                self._current_topics = list(active_topics)
                logger.info(
                    "Conectado ao broker MQTT %s:%s (%s), %s tópico(s).",
                    endpoint.host,
                    endpoint.port,
                    endpoint.scheme,
                    len(topics),
                )
                self._update_status(
                    is_connected=True,
                    last_connected_at=timezone.now(),
                    last_error="",
                )
            else:
                self._connected.clear()
                self._update_status(
                    is_connected=False,
                    last_error=f"Conexão recusada pelo broker (código {reason_code}).",
                )

        def on_disconnect(client_, userdata, flags, reason_code, properties=None):  # noqa: ANN001, ARG001
            self._connected.clear()
            self._update_status(
                is_connected=False,
                last_disconnected_at=timezone.now(),
                last_error=f"Conexão MQTT encerrada (código {reason_code}).",
            )
            logger.warning("Desconectado do broker MQTT: %s", reason_code)

        def on_message(client_, userdata, message):  # noqa: ANN001, ARG001
            self._queue.put((message.topic, bytes(message.payload)))

        client.on_connect = on_connect
        client.on_disconnect = on_disconnect
        client.on_message = on_message
        self._client = client
        client.connect(endpoint.host, endpoint.port, keepalive=config.keepalive)
        client.loop_start()
        last_refresh = 0.0
        try:
            while not self._stop.is_set() and not self._reload.is_set():
                self._flush_messages()
                now = time.monotonic()
                if now - last_refresh >= 2:
                    last_refresh = now
                    fresh = self._load_config()
                    if fresh is None or not fresh.enabled:
                        break
                    fresh_topics = broker_topics()
                    if _fingerprint(fresh, fresh_topics) != self._last_fingerprint:
                        logger.info("Configuração MQTT alterada; reconectando.")
                        break
                    if fresh_topics != self._current_topics and self._connected.is_set():
                        self._resubscribe(fresh_topics, fresh.qos)
                time.sleep(0.25)
        finally:
            self._flush_messages()
            try:
                client.disconnect()
                client.loop_stop()
            except Exception:  # noqa: BLE001
                pass
            self._connected.clear()
            close_old_connections()

    def _resubscribe(self, topics: list[str], qos: int) -> None:
        client = self._client
        if client is None:
            return
        added = [topic for topic in topics if topic not in self._current_topics]
        removed = [topic for topic in self._current_topics if topic not in topics]
        for topic in removed:
            client.unsubscribe(topic)
        for topic in added:
            client.subscribe(topic, qos=qos)
        self._current_topics = list(topics)
        if added or removed:
            logger.info("Tópicos MQTT atualizados (+%s/-%s).", len(added), len(removed))

    def _flush_messages(self) -> None:
        if self._queue.empty():
            return
        records: list[tuple[str, bytes]] = []
        limit = max(1, int(getattr(settings, "MQTT_BATCH_SIZE", 50)))
        while len(records) < limit:
            try:
                records.append(self._queue.get_nowait())
            except queue.Empty:
                break
        if not records:
            return
        close_old_connections()
        try:
            result = ingest_messages(records)
            self._update_status(
                last_message_at=timezone.now(),
                is_connected=self._connected.is_set(),
            )
            logger.info(
                "Lote MQTT gravado: %s aceitas, %s rejeitadas, %s não vinculadas.",
                result["accepted"],
                result["rejected"],
                result["unlinked"],
            )
        except Exception:  # noqa: BLE001
            logger.exception("Falha ao gravar lote MQTT.")
            self._update_status(last_error="Falha ao gravar mensagens MQTT no banco.")
        finally:
            close_old_connections()

    # ---------------------------------------------------------------- helpers
    def _load_config(self) -> MqttBrokerConfig | None:
        try:
            return MqttBrokerConfig.get_solo()
        except (OperationalError, ProgrammingError):
            return None

    def _update_status(self, **fields) -> None:
        try:
            MqttBrokerConfig.get_solo()
            MqttBrokerConfig.objects.filter(pk=1).update(**fields)
        except (OperationalError, ProgrammingError):
            pass

    def _wait(self, seconds: float) -> None:
        self._stop.wait(timeout=seconds)
        self._reload.wait(timeout=0)


def _safe_error(exc: Exception) -> str:
    name = type(exc).__name__
    text = str(exc).replace("\n", " ").strip()
    return f"{name}: {text}"[:500] if text else name


manager = MqttBrokerManager()


def should_autostart() -> bool:
    if not getattr(settings, "MQTT_WORKER_ENABLED", True):
        return False
    argv = list(sys.argv)
    tokens = {os.path.basename(argument) for argument in argv}
    if any(command in tokens for command in SKIP_COMMANDS):
        return False
    if not tokens & SERVER_COMMANDS:
        return False
    if "runserver" in argv and "--noreload" not in argv:
        if os.environ.get("RUN_MAIN") != "true":
            return False
    return True


def maybe_start_manager() -> None:
    if should_autostart():
        manager.start()
