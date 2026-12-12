"""Ingere uma mensagem de teste sem broker MQTT (útil para smoke tests)."""

from __future__ import annotations

import json

from django.core.management.base import BaseCommand, CommandError

from apps.telemetry.services import ingest_message


class Command(BaseCommand):
    help = "Persiste uma mensagem de telemetria de exemplo para validar a leitura."

    def add_arguments(self, parser):  # noqa: ANN001
        parser.add_argument("--topic", required=True)
        parser.add_argument(
            "--payload",
            default='{"temperatura": 70, "motor": {"rpm": 1750}}',
            help="JSON do payload.",
        )

    def handle(self, *args, **options):  # noqa: ANN002, ANN003
        try:
            json.loads(options["payload"])
        except json.JSONDecodeError as exc:
            raise CommandError(f"Payload inválido: {exc}") from exc
        message = ingest_message(options["topic"], options["payload"])
        self.stdout.write(
            self.style.SUCCESS(f"Mensagem {message.id} gravada com status {message.status}.")
        )
