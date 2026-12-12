from __future__ import annotations

import logging
import signal
import time
from collections.abc import Iterable

from django.conf import settings
from django.core.management.base import BaseCommand

from apps.telemetry.models import TelemetrySource
from apps.telemetry.services import ingest_messages

logger = logging.getLogger(__name__)


class Command(BaseCommand):
    help = "Consome mensagens MQTT e persiste a telemetria bruta dos ativos conectados."

    def add_arguments(self, parser):  # noqa: ANN001
        parser.add_argument("--broker", default=settings.MQTT_BROKER_HOST)
        parser.add_argument("--port", type=int, default=settings.MQTT_BROKER_PORT)
        parser.add_argument("--client-id", default=settings.MQTT_CLIENT_ID)
        parser.add_argument(
            "--topic",
            action="append",
            default=[],
            help="Tópico adicional (pode ser repetido). Padrão: tópicos das fontes ativas.",
        )
        parser.add_argument(
            "--once",
            action="store_true",
            help="Conecta, assina, aguarda até o primeiro lote e encerra.",
        )
        parser.add_argument("--batch-size", type=int, default=settings.MQTT_BATCH_SIZE)
        parser.add_argument(
            "--self-test", action="store_true", help="Valida configuração sem conectar."
        )

    def handle(self, *args, **options):  # noqa: ANN002, ANN003
        topics = self._topics(options["topic"])
        if options["self_test"]:
            self.stdout.write(
                self.style.SUCCESS(
                    f"Configuração válida: broker={options['broker']}:{options['port']} "
                    f"tópicos={topics}"
                )
            )
            return
        try:
            import paho.mqtt.client as mqtt
        except ImportError as exc:  # pragma: no cover
            raise SystemExit("paho-mqtt não instalado. Execute `uv sync`.") from exc

        buffer: list[tuple[str, bytes]] = []
        running = {"value": True, "connected": False, "received": 0}

        def flush():  # noqa: ANN202
            if not buffer:
                return
            batch, buffer[:] = list(buffer), []
            try:
                results = ingest_messages(batch)
                logger.info(
                    "Lote MQTT gravado: %s aceitas, %s rejeitadas, %s não vinculadas",
                    results["accepted"],
                    results["rejected"],
                    results["unlinked"],
                )
            except Exception:  # noqa: BLE001
                logger.exception("Falha ao gravar lote MQTT; mensagens serão descartadas")
            running["received"] += len(batch)

        def on_connect(client, userdata, flags, reason_code, properties=None):  # noqa: ANN001, ARG001
            if reason_code == 0:
                running["connected"] = True
                logger.info("Conectado ao broker MQTT em %s:%s", options["broker"], options["port"])
                for topic in topics:
                    client.subscribe(topic)
                    logger.info("Assinado: %s", topic)
            else:
                logger.warning("Conexão MQTT recusada: %s", reason_code)

        def on_disconnect(client, userdata, flags, reason_code, properties=None):  # noqa: ANN001, ARG001
            running["connected"] = False
            logger.warning("Desconectado do broker MQTT (código %s)", reason_code)

        def on_message(client, userdata, message):  # noqa: ANN001, ARG001
            buffer.append((message.topic, message.payload))
            if len(buffer) >= options["batch_size"]:
                flush()

        client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id=options["client-id"])
        if settings.MQTT_USERNAME:
            client.username_pw_set(settings.MQTT_USERNAME, settings.MQTT_PASSWORD)
        if settings.MQTT_USE_TLS:
            client.tls_set()
        client.on_connect = on_connect
        client.on_disconnect = on_disconnect
        client.on_message = on_message
        client.reconnect_delay_set(min_delay=1, max_delay=60)

        def stop(signum, frame):  # noqa: ANN001, ARG001
            running["value"] = False
            client.disconnect()

        signal.signal(signal.SIGTERM, stop)
        signal.signal(signal.SIGINT, stop)

        attempt = 0
        while running["value"]:
            try:
                client.connect(options["broker"], options["port"], keepalive=60)
                client.loop_start()
                attempt = 0
                while running["value"]:
                    if options["once"] and running["received"] > 0:
                        running["value"] = False
                        break
                    time.sleep(0.5)
                client.loop_stop()
                flush()
                client.disconnect()
                break
            except (OSError, ConnectionError) as exc:
                attempt += 1
                delay = min(60, 2**attempt)
                logger.warning(
                    "Broker indisponível (%s). Reconectando em %ss (tentativa %s).",
                    exc,
                    delay,
                    attempt,
                )
                if options["once"]:
                    raise SystemExit(f"Não foi possível conectar ao broker: {exc}") from exc
                time.sleep(delay)

    def _topics(self, extra: Iterable[str]) -> list[str]:
        topics = list(dict.fromkeys(extra))
        source_topics = list(
            TelemetrySource.objects.filter(is_active=True).values_list("topic", flat=True)
        )
        for topic in source_topics:
            if topic not in topics:
                topics.append(topic)
        for topic in settings.MQTT_TOPICS:
            if topic not in topics:
                topics.append(topic)
        return topics
