"""Consumidor MQTT (TCP ou WebSocket) com reconexão e gravação em lote."""

from __future__ import annotations

import logging
import time
from dataclasses import dataclass
from urllib.parse import urlparse

from apps.telemetry.services import store_message

logger = logging.getLogger(__name__)

SCHEMES = {"ws", "wss", "mqtt", "mqtts", "tcp"}
DEFAULT_PORTS = {"ws": 80, "wss": 443, "mqtt": 1883, "mqtts": 8883, "tcp": 1883}


@dataclass(frozen=True)
class BrokerConfig:
    """Parâmetros de conexão extraídos da URL configurada no ADMIN."""

    host: str
    port: int
    transport: str
    tls: bool
    ws_path: str | None


def parse_broker_url(url: str) -> BrokerConfig:
    """Aceita ``ws://``, ``wss://``, ``mqtt://``, ``mqtts://`` e ``tcp://``."""
    raw = (url or "").strip()
    if not raw:
        raise ValueError("Informe a URL do broker MQTT.")
    if "://" not in raw:
        raw = f"mqtt://{raw}"

    parsed = urlparse(raw)
    scheme = (parsed.scheme or "").lower()
    if scheme not in SCHEMES:
        raise ValueError(
            "Esquema inválido na URL do broker. Use ws://, wss://, mqtt:// ou mqtts://."
        )
    if not parsed.hostname:
        raise ValueError("URL do broker sem host válido.")

    transport = "websockets" if scheme in {"ws", "wss"} else "tcp"
    tls = scheme in {"wss", "mqtts"}
    port = parsed.port or DEFAULT_PORTS[scheme]
    ws_path = None
    if transport == "websockets":
        ws_path = parsed.path or "/mqtt"

    return BrokerConfig(
        host=parsed.hostname,
        port=port,
        transport=transport,
        tls=tls,
        ws_path=ws_path,
    )


def build_client(
    *,
    client_id: str = "cmms-senai-ingest",
    transport: str = "tcp",
    tls: bool = False,
    ws_path: str | None = None,
):
    import paho.mqtt.client as mqtt

    client = mqtt.Client(
        callback_api_version=mqtt.CallbackAPIVersion.VERSION2,
        client_id=client_id,
        transport=transport,
    )
    if transport == "websockets" and ws_path:
        client.ws_set_options(path=ws_path)
    if tls:
        client.tls_set()
    return client


class MqttIngestor:
    """Assina um filtro de tópicos e persiste cada mensagem recebida."""

    def __init__(
        self,
        *,
        host: str,
        port: int,
        transport: str = "tcp",
        tls: bool = False,
        ws_path: str | None = None,
        topic_filter: str = "#",
        username: str = "",
        password: str = "",
        client=None,
        batch_size: int = 50,
        client_id: str = "cmms-senai-ingest",
        qos: int = 0,
        max_connect_attempts: int | None = None,
        store=store_message,
    ):
        self.host = host
        self.port = port
        self.transport = transport
        self.topic_filter = topic_filter or "#"
        self.username = username
        self.password = password
        self.qos = qos
        self.batch_size = batch_size
        self.max_connect_attempts = max_connect_attempts
        self._store = store
        self.client = client or build_client(
            client_id=client_id, transport=transport, tls=tls, ws_path=ws_path
        )
        self._buffer: list[tuple[str, str]] = []
        self._attempt = 0
        self._configure_callbacks()

    def _configure_callbacks(self) -> None:
        self.client.on_connect = self.on_connect
        self.client.on_message = self.on_message
        self.client.on_disconnect = self.on_disconnect

    # ------------------------------------------------------------------ callbacks
    def on_connect(self, client, userdata, flags, reason_code, properties=None) -> None:
        client.subscribe(self.topic_filter, qos=self.qos)
        self._attempt = 0
        logger.info(
            "MQTT conectado em %s:%s (%s), assinando %s",
            self.host,
            self.port,
            self.transport,
            self.topic_filter,
        )

    def on_disconnect(self, client, userdata, *args) -> None:
        logger.warning("MQTT desconectado de %s:%s; reconectando.", self.host, self.port)

    def on_message(self, client, userdata, message) -> None:
        raw = message.payload.decode("utf-8", errors="replace") if message.payload else ""
        self._buffer.append((message.topic, raw))
        if len(self._buffer) >= self.batch_size:
            self.flush()

    # ---------------------------------------------------------------------- ciclos
    def flush(self) -> int:
        batch, self._buffer = self._buffer, []
        stored = 0
        for topic, raw in batch:
            try:
                self._store(topic=topic, raw=raw)
                stored += 1
            except Exception:  # noqa: BLE001 - uma mensagem ruim não derruba a ingestão
                logger.exception("Falha ao gravar mensagem do tópico %s", topic)
        return stored

    def connect_with_retry(self) -> None:
        attempts = 0
        while True:
            try:
                if self.username:
                    self.client.username_pw_set(self.username, self.password)
                self.client.connect(self.host, self.port, keepalive=60)
                return
            except Exception as exc:  # noqa: BLE001 - qualquer falha de rede
                delay = min(60.0, 2 ** max(self._attempt, 0))
                self._attempt += 1
                attempts += 1
                logger.warning(
                    "Falha ao conectar no broker (%s). Nova tentativa em %.0fs.", exc, delay
                )
                if self.max_connect_attempts and attempts >= self.max_connect_attempts:
                    raise
                time.sleep(delay)

    def start(self) -> None:
        """Conecta e mantém o laço de rede em segundo plano."""
        self.connect_with_retry()
        self.client.loop_start()

    def stop(self) -> None:
        try:
            self.client.loop_stop()
            self.client.disconnect()
        except Exception:  # noqa: BLE001 - encerramento best-effort
            logger.debug("Falha ao encerrar o cliente MQTT.", exc_info=True)
        self.flush()

    def run(self, *, once: bool = False) -> None:
        self.connect_with_retry()
        try:
            if once:
                self.client.loop(timeout=1.0)
            else:
                self.client.loop_forever()
        finally:
            self.flush()
