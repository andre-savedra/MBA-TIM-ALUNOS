"""Supervisor da conexão MQTT: mantém o WebSocket ativo e recarrega a configuração."""

from __future__ import annotations

import atexit
import logging
import os
import sys
import threading
import time
from dataclasses import dataclass
from pathlib import Path

from django.utils import timezone

from apps.integrations.models import MqttSettings
from apps.telemetry.ingest import MqttIngestor, parse_broker_url
from apps.telemetry.services import store_message

logger = logging.getLogger(__name__)

CHECK_INTERVAL_SECONDS = 2.0
RETRY_DELAY_SECONDS = 5.0


@dataclass(frozen=True)
class SupervisorConfig:
    enabled: bool
    broker_url: str
    username: str
    password: str
    topic_filter: str
    qos: int

    @property
    def signature(self) -> tuple:
        return (
            self.enabled,
            self.broker_url,
            self.username,
            self.password,
            self.topic_filter,
            self.qos,
        )

    @property
    def has_broker(self) -> bool:
        return bool((self.broker_url or "").strip())


def load_config() -> SupervisorConfig:
    settings_obj = MqttSettings.load()
    return SupervisorConfig(
        enabled=settings_obj.enabled,
        broker_url=settings_obj.broker_url,
        username=settings_obj.username,
        password=settings_obj.password,
        topic_filter=settings_obj.topic_filter or "#",
        qos=settings_obj.qos,
    )


def _record_status(*, connected: bool = False, error: str = "") -> None:
    fields: dict = {"last_error": error}
    if connected:
        fields["last_connected_at"] = timezone.now()
    MqttSettings.objects.filter(pk=1).update(**fields)


def _record_message() -> None:
    MqttSettings.objects.filter(pk=1).update(last_message_at=timezone.now())


def _store_and_track(topic: str, raw: str):
    message = store_message(topic=topic, raw=raw)
    _record_message()
    return message


class MqttSupervisor:
    """Monitora a configuração no banco e mantém a conexão MQTT viva.

    Alterações salvas pelo ADMIN são aplicadas em até ``interval`` segundos,
    sem reiniciar o backend.
    """

    def __init__(
        self,
        *,
        interval: float = CHECK_INTERVAL_SECONDS,
        retry_delay: float = RETRY_DELAY_SECONDS,
        ingestor_factory=MqttIngestor,
    ):
        self.interval = interval
        self.retry_delay = retry_delay
        self.ingestor_factory = ingestor_factory
        self._ingestor: MqttIngestor | None = None
        self._signature: tuple | None = None
        self._last_attempt: float = 0.0

    def _stop_ingestor(self) -> None:
        if self._ingestor is not None:
            try:
                self._ingestor.stop()
            finally:
                self._ingestor = None

    def _start_ingestor(self, config: SupervisorConfig) -> None:
        broker = parse_broker_url(config.broker_url)
        ingestor = self.ingestor_factory(
            host=broker.host,
            port=broker.port,
            transport=broker.transport,
            tls=broker.tls,
            ws_path=broker.ws_path,
            topic_filter=config.topic_filter,
            username=config.username,
            password=config.password,
            qos=config.qos,
            store=_store_and_track,
            # Uma tentativa por ciclo: falhas são registradas e o supervisor
            # tenta novamente após ``retry_delay``, sem bloquear a thread.
            max_connect_attempts=1,
        )
        ingestor.start()
        self._ingestor = ingestor
        _record_status(connected=True)

    def apply(self, config: SupervisorConfig) -> None:
        """Aplica a configuração atual, reconectando apenas quando necessário."""
        self._signature = config.signature
        self._last_attempt = time.monotonic()

        if not config.enabled or not config.has_broker:
            self._stop_ingestor()
            _record_status(error="")
            return

        self._stop_ingestor()
        try:
            self._start_ingestor(config)
            logger.info(
                "MQTT ativo em %s (filtro %s)", config.broker_url, config.topic_filter
            )
        except Exception as exc:  # noqa: BLE001 - erro de configuração/rede
            logger.exception("Não foi possível conectar ao broker MQTT.")
            self._stop_ingestor()
            _record_status(error=str(exc)[:500])

    def tick(self) -> None:
        config = load_config()
        if config.signature != self._signature:
            self.apply(config)
            return

        if config.enabled and config.has_broker and self._ingestor is None:
            # A conexão caiu ou falhou: nova tentativa após o intervalo de espera.
            if time.monotonic() - self._last_attempt >= self.retry_delay:
                self.apply(config)
            return

        if self._ingestor is not None:
            self._ingestor.flush()

    def run(self, stop_event: threading.Event) -> None:
        logger.info("Supervisor MQTT iniciado.")
        while not stop_event.is_set():
            try:
                self.tick()
            except Exception:  # noqa: BLE001 - o supervisor nunca deve morrer
                logger.exception("Erro no supervisor MQTT.")
            stop_event.wait(self.interval)
        self._stop_ingestor()
        logger.info("Supervisor MQTT encerrado.")


# ---------------------------------------------------------------- execução embutida
_background_thread: threading.Thread | None = None
_background_stop: threading.Event | None = None


def should_start_background_supervisor(
    argv: list[str] | None = None, env: dict[str, str] | None = None
) -> bool:
    """Evita subir o supervisor em testes, migrações e no processo pai do runserver."""
    argv = list(argv if argv is not None else sys.argv)
    env = env if env is not None else os.environ
    program = Path(argv[0]).name.lower() if argv else ""

    if "pytest" in program or (argv and "pytest" in argv[0].lower()):
        return False

    skip_commands = {
        "test",
        "testserver",
        "check",
        "migrate",
        "makemigrations",
        "showmigrations",
        "collectstatic",
        "shell",
        "dbshell",
        "flush",
        "loaddata",
        "dumpdata",
        "seed_demo",
        "ingest_mqtt",
        "mqtt_worker",
        "createsuperuser",
    }
    if any(command in argv for command in skip_commands):
        return False

    if "runserver" in argv:
        if env.get("RUN_MAIN") == "true":
            return True
        return "--noreload" in argv

    return True


def start_background_supervisor() -> bool:
    """Sobe o supervisor em uma thread daemon (idempotente)."""
    global _background_thread, _background_stop

    if not should_start_background_supervisor():
        return False
    if _background_thread is not None and _background_thread.is_alive():
        return False

    _background_stop = threading.Event()
    supervisor = MqttSupervisor()
    thread = threading.Thread(
        target=supervisor.run,
        args=(_background_stop,),
        name="cmms-mqtt-supervisor",
        daemon=True,
    )
    thread.start()
    _background_thread = thread

    def _shutdown() -> None:
        if _background_stop is not None:
            _background_stop.set()

    atexit.register(_shutdown)
    return True


def stop_background_supervisor() -> None:
    global _background_thread
    if _background_stop is not None:
        _background_stop.set()
    if _background_thread is not None:
        _background_thread.join(timeout=5)
        _background_thread = None


def run_supervisor_forever(interval: float = CHECK_INTERVAL_SECONDS) -> None:
    """Versão para o comando de gerenciamento (processo dedicado)."""
    stop_event = threading.Event()
    supervisor = MqttSupervisor(interval=interval)
    try:
        supervisor.run(stop_event)
    except KeyboardInterrupt:
        stop_event.set()
        supervisor._stop_ingestor()
