"""Comando que mantém a conexão MQTT configurada no ADMIN ativa."""

from __future__ import annotations

from django.core.management.base import BaseCommand

from apps.integrations.models import MqttSettings
from apps.telemetry.supervisor import run_supervisor_forever


class Command(BaseCommand):
    help = "Mantém a conexão MQTT (TCP ou WebSocket) configurada no ADMIN e grava a telemetria."

    def add_arguments(self, parser):
        parser.add_argument(
            "--interval",
            type=float,
            default=2.0,
            help="Intervalo (segundos) para recarregar a configuração e gravar lotes",
        )

    def handle(self, *args, **options):
        config = MqttSettings.load()
        if config.enabled and config.broker_url:
            self.stdout.write(
                f"Supervisor MQTT iniciado em {config.broker_url} "
                f"(filtro {config.topic_filter or '#'})."
            )
        else:
            self.stdout.write(
                "MQTT ainda não habilitado. Configure em Administração → MQTT; "
                "este processo aplicará a configuração automaticamente."
            )
        run_supervisor_forever(interval=options["interval"])
