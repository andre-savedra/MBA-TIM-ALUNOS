from __future__ import annotations

from django.db import transaction
from django.db.models.signals import post_save
from django.dispatch import receiver

from apps.ml.services import evaluate_message
from apps.telemetry.models import TelemetryMessage


@receiver(post_save, sender=TelemetryMessage, dispatch_uid="ml_evaluate_telemetry_message")
def schedule_evaluation(sender, instance, created, **kwargs):  # noqa: ANN001, ARG001
    """Avalia a mensagem nos modelos em background, após o commit da ingestão."""
    if not created:
        return
    if instance.status != TelemetryMessage.Status.ACCEPTED or instance.source_id is None:
        return

    def _run() -> None:
        try:
            evaluate_message(instance)
        except Exception:  # noqa: BLE001 - o gancho nunca pode derrubar a ingestão
            import logging

            logging.getLogger(__name__).exception(
                "Falha na avaliação de anomalias da mensagem %s", instance.pk
            )

    transaction.on_commit(_run)
