from __future__ import annotations

import json
import re
from datetime import datetime
from fnmatch import fnmatch

from django.db import transaction
from django.utils import timezone
from django.utils.dateparse import parse_datetime

from apps.telemetry.models import TelemetryMessage, TelemetrySource


def flatten_payload(payload, prefix: str = "") -> dict:  # noqa: ANN001
    """Extrai variáveis de um JSON aninhado sem normalizar a escrita original.

    Chaves aninhadas viram caminhos com ponto (``motor.temperatura``). Listas
    são preservadas como valor para não inventar semântica que o payload não tem.
    """

    result: dict = {}
    if isinstance(payload, dict):
        for key, value in payload.items():
            path = f"{prefix}.{key}" if prefix else str(key)
            if isinstance(value, dict):
                result.update(flatten_payload(value, path))
            else:
                result[path] = value
    elif prefix:
        result[prefix] = payload
    else:
        result["value"] = payload
    return result


def is_number(value) -> bool:  # noqa: ANN001
    return isinstance(value, (int, float)) and not isinstance(value, bool)


MAX_READINGS_PER_MESSAGE = 5000


def _expand(value, prefix: str) -> list[dict]:  # noqa: ANN001
    """Achata um JSON abrindo listas de objetos em uma linha por elemento.

    ``{"data": [{"timestamp": t, "data": {"velX": 1}}]}`` vira
    ``[{"data[].timestamp": t, "data[].data.velX": 1}]``. O ``[]`` no caminho
    indica que a variável veio de dentro de uma lista.
    """

    if isinstance(value, dict):
        rows: list[dict] = [{}]
        for key, child in value.items():
            path = f"{prefix}.{key}" if prefix else str(key)
            sub = _expand(child, path)
            rows = [{**row, **extra} for row in rows for extra in sub][:MAX_READINGS_PER_MESSAGE]
        return rows
    if isinstance(value, list) and value and all(isinstance(item, dict) for item in value):
        rows = []
        for item in value:
            rows.extend(_expand(item, f"{prefix}[]"))
            if len(rows) >= MAX_READINGS_PER_MESSAGE:
                break
        return rows[:MAX_READINGS_PER_MESSAGE]
    return [{prefix or "value": value}]


def _reading_timestamp(row: dict, fallback: datetime) -> datetime:
    """Usa o carimbo de tempo da própria leitura; sem ele, o horário de recebimento."""

    candidates = sorted(
        (key for key in row if key.rsplit(".", 1)[-1].lower() == "timestamp"),
        key=lambda key: key.count(".") + key.count("[]"),
        reverse=True,
    )
    for key in candidates:
        value = row[key]
        if isinstance(value, str):
            parsed = parse_datetime(value.replace("Z", "+00:00"))
            if parsed is not None:
                return parsed if not timezone.is_naive(parsed) else timezone.make_aware(parsed)
    return fallback


def expand_readings(payload, received_at: datetime) -> list[tuple[datetime, dict]]:  # noqa: ANN001
    """Uma mensagem pode trazer várias leituras (ex.: série do MFM).

    Devolve ``[(instante, variaveis_achatadas), ...]``. Payloads sem listas de
    objetos continuam produzindo uma única leitura, com as mesmas chaves de
    :func:`flatten_payload`.
    """

    if not isinstance(payload, dict):
        return [(received_at, flatten_payload(payload))]
    return [(_reading_timestamp(row, received_at), row) for row in _expand(payload, "")]


def variable_group(name: str) -> tuple[str, str]:
    """Separa ``data[].data.velX`` em grupo ``data[].data`` e rótulo ``velX``."""

    if "." not in name:
        return "", name
    group, label = name.rsplit(".", 1)
    return group, label


def mqtt_topic_matches(pattern: str, topic: str) -> bool:
    """Suporta curingas MQTT ``+`` (um nível) e ``#`` (vários níveis)."""

    if pattern == topic:
        return True
    regex = ""
    for part in re.split(r"([+#])", pattern):
        if part == "+":
            regex += r"[^/]+"
        elif part == "#":
            regex += r".*"
        else:
            regex += re.escape(part)
    return re.fullmatch(regex, topic) is not None or fnmatch(topic, pattern)


def resolve_source(topic: str) -> TelemetrySource | None:
    exact = TelemetrySource.objects.filter(topic=topic, is_active=True).first()
    if exact:
        return exact
    for source in TelemetrySource.objects.filter(is_active=True):
        if mqtt_topic_matches(source.topic, topic):
            return source
    return None


@transaction.atomic
def ingest_message(topic: str, raw_payload: bytes | str, received_at: datetime | None = None):
    """Persiste uma mensagem bruta, preservando o payload original.

    Mensagens inválidas ou de tópico desconhecido são registradas e não
    interrompem a ingestão.
    """

    if isinstance(raw_payload, bytes):
        text = raw_payload.decode("utf-8", errors="replace")
    else:
        text = raw_payload
    source = resolve_source(topic)
    received_at = received_at or timezone.now()
    try:
        payload = json.loads(text)
    except (json.JSONDecodeError, TypeError):
        return TelemetryMessage.objects.create(
            source=source,
            topic=topic,
            received_at=received_at,
            payload=None,
            raw_payload=text,
            status=TelemetryMessage.Status.REJECTED,
            error="Payload não é JSON válido.",
        )
    status = TelemetryMessage.Status.ACCEPTED if source else TelemetryMessage.Status.UNLINKED
    return TelemetryMessage.objects.create(
        source=source,
        topic=topic,
        received_at=received_at,
        payload=payload,
        raw_payload=text,
        status=status,
        error="" if source else "Tópico sem ativo associado.",
    )


def ingest_messages(records: list[tuple[str, bytes | str]], received_at=None):  # noqa: ANN001
    """Grava um lote de mensagens, mantendo o processamento após erros."""

    results = {"accepted": 0, "rejected": 0, "unlinked": 0}
    for topic, raw in records:
        message = ingest_message(topic, raw, received_at=received_at)
        results[message.status] += 1
    return results


def query_messages(source: TelemetrySource, start=None, end=None):  # noqa: ANN001
    qs = TelemetryMessage.objects.filter(source=source)
    if start:
        qs = qs.filter(received_at__gte=start)
    if end:
        qs = qs.filter(received_at__lte=end)
    return qs.order_by("-received_at")


def latest_messages(source: TelemetrySource, since=None, limit: int = 20):  # noqa: ANN001
    qs = TelemetryMessage.objects.filter(source=source)
    if since:
        qs = qs.filter(received_at__gt=since)
    return qs.order_by("-received_at")[:limit]


def available_variables(source: TelemetrySource, start=None, end=None) -> list[dict]:  # noqa: ANN001
    qs = query_messages(source, start, end)[:500]
    stats: dict[str, dict] = {}
    scanned = 0
    for message in qs:
        if not isinstance(message.payload, dict):
            continue
        for _, row in expand_readings(message.payload, message.received_at):
            scanned += 1
            for key, value in row.items():
                group, label = variable_group(key)
                entry = stats.setdefault(
                    key,
                    {"name": key, "numeric": False, "count": 0, "group": group, "label": label},
                )
                entry["count"] += 1
                if is_number(value):
                    entry["numeric"] = True
        if scanned >= 5000:
            break
    return sorted(stats.values(), key=lambda item: (item["group"], item["name"]))


def series(
    source: TelemetrySource,
    variable: str,
    start=None,
    end=None,
    limit: int = 2000,
) -> dict:  # noqa: ANN001
    messages = list(query_messages(source, start, end).order_by("-received_at")[:limit])
    messages.reverse()
    by_instant: dict[datetime, float | None] = {}
    numeric_found = False
    variable_found = False
    for message in messages:
        rows = (
            expand_readings(message.payload, message.received_at)
            if isinstance(message.payload, dict)
            else [(message.received_at, {})]
        )
        for instant, flattened in rows:
            value = None
            if variable in flattened:
                variable_found = True
                if is_number(flattened[variable]):
                    numeric_found = True
                    value = flattened[variable]
            # A mesma leitura pode chegar em mais de uma mensagem: vale a última com valor.
            if value is not None or instant not in by_instant:
                by_instant[instant] = value
    points = [
        {"timestamp": instant.isoformat(), "value": value}
        for instant, value in sorted(by_instant.items())
    ][-5000:]
    if not variable_found:
        return {
            "variable": variable,
            "numeric": False,
            "points": [],
            "gaps": 0,
            "message": f"A variável '{variable}' não foi encontrada no período.",
        }
    if not numeric_found:
        return {
            "variable": variable,
            "numeric": False,
            "points": [],
            "gaps": len(points),
            "message": "A variável selecionada não é numérica e não pode ser plotada.",
        }
    return {
        "variable": variable,
        "numeric": True,
        "points": points,
        "gaps": sum(1 for point in points if point["value"] is None),
    }


def parse_since(value: str | None, end_of_day: bool = False):
    if not value:
        return None
    parsed = parse_datetime(value)
    if parsed is None:
        from datetime import date, time

        try:
            parsed_date = date.fromisoformat(value)
        except ValueError as exc:
            raise ValueError("Data inválida.") from exc
        moment = time.max if end_of_day else time.min
        parsed = datetime.combine(parsed_date, moment, tzinfo=timezone.get_current_timezone())
    if timezone.is_naive(parsed):
        parsed = timezone.make_aware(parsed)
    return parsed
