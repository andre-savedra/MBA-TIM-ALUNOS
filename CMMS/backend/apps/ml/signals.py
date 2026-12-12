from __future__ import annotations

import logging

from django.db import transaction
from django.db.models.signals import post_save
from django.dispatch import receiver

from apps.telemetry.models import TelemetryMessage

logger = logging.getLogger(__name__)


def _run(message_id) -> None:  # noqa: ANN001
    from apps.ml.services import evaluate_message

    try:
        evaluate_message(message_id)
    except Exception:  # noqa: BLE001
        # O detector nunca pode derrubar a ingestão de telemetria.
        logger.exception("Falha ao avaliar a mensagem %s no detector", message_id)


@receiver(post_save, sender=TelemetryMessage)
def avaliar_mensagem(sender, instance, created, **kwargs):  # noqa: ANN001, ARG001
    if created and instance.source_id and instance.status == TelemetryMessage.Status.ACCEPTED:
        transaction.on_commit(lambda: _run(instance.pk))
