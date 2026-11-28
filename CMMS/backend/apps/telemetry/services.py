"""Serviços de telemetria: ingestão, achateamento do JSON e séries temporais."""

from __future__ import annotations

import json
from datetime import datetime, timedelta
from typing import Any

from django.utils import timezone
from rest_framework.exceptions import ValidationError

from apps.telemetry.models import TelemetryMessage, TelemetrySource


def flatten_payload(payload: Any, prefix: str = "") -> dict[str, Any]:
    """Achata o JSON em caminhos pontuados sem alterar a estrutura armazenada.

    Listas usam o índice como segmento (``motor.0.rpm``).
    """
    flat: dict[str, Any] = {}
    if isinstance(payload, dict):
        for key, value in payload.items():
            path = f"{prefix}.{key}" if prefix else str(key)
            flat |= flatten_payload(value, path)
    elif isinstance(payload, list):
        for index, value in enumerate(payload):
            path = f"{prefix}.{index}" if prefix else str(index)
            flat |= flatten_payload(value, path)
    else:
        flat[prefix] = payload
    return flat


def numeric_variables(payload: Any) -> dict[str, float]:
    flat = flatten_payload(payload)
    return {
        key: float(value)
        for key, value in flat.items()
        if isinstance(value, (int, float)) and not isinstance(value, bool)
    }


def store_message(*, topic: str, raw: str, received_at: datetime | None = None):
    """Persiste a mensagem bruta vinculando-a à fonte, quando o tópico existir."""
    received_at = received_at or timezone.now()
    source = TelemetrySource.objects.filter(topic=topic).select_related("asset").first()

    try:
        payload = json.loads(raw)
    except (TypeError, ValueError) as exc:
        return TelemetryMessage.objects.create(
            source=source,
            topic=topic,
            payload=None,
            raw_payload=raw[:20000],
            received_at=received_at,
            status="rejected",
            error=f"Payload não é JSON válido: {exc}",
        )

    message = TelemetryMessage.objects.create(
        source=source,
        topic=topic,
        payload=payload,
        raw_payload=raw[:20000],
        received_at=received_at,
        status="accepted" if source else "unlinked",
    )
    if source is not None:
        TelemetrySource.objects.filter(pk=source.pk).update(last_message_at=received_at)
    return message


def parse_range(params) -> tuple[datetime | None, datetime | None]:
    """Interpreta ``start``/``end`` (ISO 8601) e valida o intervalo."""

    def parse(value: str | None):
        if not value:
            return None
        try:
            parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
        except ValueError as exc:
            raise ValidationError({"detail": f"Data inválida: {value}"}) from exc
        if timezone.is_naive(parsed):
            parsed = timezone.make_aware(parsed, timezone.get_current_timezone())
        return parsed

    start, end = parse(params.get("start")), parse(params.get("end"))
    if start and end and start > end:
        raise ValidationError({"detail": "A data inicial não pode ser posterior à final."})
    return start, end


def messages_in_range(source: TelemetrySource, start, end):
    queryset = TelemetryMessage.objects.filter(source=source).order_by("-received_at", "-id")
    if start:
        queryset = queryset.filter(received_at__gte=start)
    if end:
        queryset = queryset.filter(received_at__lte=end)
    return queryset


def latest_messages(source: TelemetrySource, since: datetime | None = None, limit: int = 20):
    queryset = TelemetryMessage.objects.filter(source=source)
    if since:
        queryset = queryset.filter(received_at__gt=since)
    return list(queryset.order_by("-received_at", "-id")[:limit])


def build_series(source: TelemetrySource, variable: str, start, end) -> dict:
    """Série temporal de uma variável, preservando lacunas (sem interpolar)."""
    if end is None:
        end = timezone.now()
    if start is None:
        start = end - timedelta(days=1)

    messages = list(
        TelemetryMessage.objects.filter(
            source=source, received_at__gte=start, received_at__lte=end
        )
        .order_by("received_at", "id")
        .values("received_at", "payload")
    )
    if not messages:
        return {"variable": variable, "points": [], "numeric_variables": []}

    numeric_keys: set[str] = set()
    for message in messages:
        numeric_keys.update(numeric_variables(message["payload"]).keys())

    if variable not in numeric_keys:
        raise ValidationError(
            {"variable": "A variável informada não é numérica ou não existe nas mensagens."}
        )

    points = []
    for message in messages:
        values = numeric_variables(message["payload"])
        points.append(
            {
                "timestamp": message["received_at"].isoformat(),
                "value": values.get(variable),
            }
        )

    return {
        "variable": variable,
        "start": start.isoformat(),
        "end": end.isoformat(),
        "numeric_variables": sorted(numeric_keys),
        "points": points,
    }


def backoff_delay(attempt: int, base: float = 1.0, maximum: float = 60.0) -> float:
    """Espera exponencial entre reconexões."""
    return min(maximum, base * (2 ** max(attempt, 0)))
