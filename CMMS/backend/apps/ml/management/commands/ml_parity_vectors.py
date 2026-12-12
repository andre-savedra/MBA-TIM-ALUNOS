"""Gera os vetores de paridade consumidos pelo app edge (Go)."""

from __future__ import annotations

import json
from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand

from apps.ml.parity import build_vectors


class Command(BaseCommand):
    help = "Gera edge/parity_vectors.json com casos de expansão, score e sequência."

    def add_arguments(self, parser):
        parser.add_argument(
            "--out",
            default=str(Path(settings.REPO_DIR) / "edge" / "parity_vectors.json"),
            help="Caminho do arquivo JSON de saída",
        )

    def handle(self, *args, **options):
        output = Path(options["out"])
        output.parent.mkdir(parents=True, exist_ok=True)
        vectors = build_vectors()
        output.write_text(
            json.dumps(vectors, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
        )
        cases = len(vectors["cases"])
        self.stdout.write(self.style.SUCCESS(f"{cases} casos gravados em {output}"))
