"""Worker MQTT dedicado (opcional; o processo web já inicia o gerenciador)."""

from __future__ import annotations

import time

from django.core.management.base import BaseCommand

from apps.telemetry.mqtt_manager import manager


class Command(BaseCommand):
    help = (
        "Mantém a conexão MQTT configurada no banco. Use apenas se o worker "
        "não estiver rodando no processo web."
    )

    def handle(self, *args, **options):  # noqa: ANN002, ANN003
        manager.start()
        self.stdout.write(self.style.SUCCESS("Worker MQTT iniciado."))
        try:
            while manager.running:
                time.sleep(1)
        except KeyboardInterrupt:
            pass
        finally:
            manager.stop()
