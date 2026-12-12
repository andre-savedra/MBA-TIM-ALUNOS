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


# ---------------------------------------------------------------------------
# Expansão em leituras (listas de objetos viram uma leitura por elemento).
# A função ``flatten_payload`` acima é mantida intacta por compatibilidade.
# ---------------------------------------------------------------------------
MAX_READINGS_PER_PAYLOAD = 5000
MAX_SERIES_POINTS = 5000
MAX_MESSAGES_FOR_READINGS = 20000
MAX_MESSAGES_FOR_VARIABLES = 500


def variable_group(path: str) -> str:
    """Agrupa variáveis pelo nível do JSON (``data[].data.velX`` → ``data[ ] › data``)."""
    if "." not in path:
        return "Raiz da mensagem"
    prefix = path.rsplit(".", 1)[0]
    return " › ".join(segment.replace("[]", "[ ]") for segment in prefix.split("."))


def variable_label(path: str) -> str:
    return path.rsplit(".", 1)[-1].replace("[]", "")


def _expand_tree(value, path: str = ""):  # noqa: ANN001, ANN202
    """Expande um nó JSON em linhas ``{caminho: valor}``.

    - listas de objetos geram uma linha por elemento, marcadas com ``[]``;
    - listas de valores simples continuam como um único valor;
    - objetos aninhados viram caminhos com ponto.
    """
    if isinstance(value, dict):
        rows: list[dict] = [{}]
        for key, child in value.items():
            child_path = f"{path}.{key}" if path else str(key)
            child_rows = _expand_tree(child, child_path)
            if not child_rows:
                continue
            combined: list[dict] = []
            for row in rows:
                for extra in child_rows:
                    merged = dict(row)
                    merged.update(extra)
                    combined.append(merged)
                    if len(combined) >= MAX_READINGS_PER_PAYLOAD:
                        break
                if len(combined) >= MAX_READINGS_PER_PAYLOAD:
                    break
            rows = combined
        return rows

    if isinstance(value, list) and value and all(isinstance(item, dict) for item in value):
        expanded: list[dict] = []
        for item in value:
            expanded.extend(_expand_tree(item, f"{path}[]"))
            if len(expanded) >= MAX_READINGS_PER_PAYLOAD:
                break
        return expanded[:MAX_READINGS_PER_PAYLOAD]

    return [{path: value}]


def _reading_timestamp(values: dict, fallback):  # noqa: ANN001, ANN202
    """Horário da leitura: o ``timestamp`` mais profundo do próprio elemento."""
    best: tuple[int, datetime] | None = None
    for path, value in values.items():
        if path.rsplit(".", 1)[-1] != "timestamp" or not isinstance(value, str):
            continue
        parsed = parse_datetime(value)
        if parsed is None:
            continue
        if timezone.is_naive(parsed):
            parsed = timezone.make_aware(parsed)
        depth = path.count(".")
        if best is None or depth > best[0]:
            best = (depth, parsed)
    if best is not None:
        return best[1]
    return fallback or timezone.now()


def expand_readings(payload, received_at=None) -> list[dict]:  # noqa: ANN001
    """Converte um payload em leituras ``{t: datetime, v: {...}}``.

    Payload sem lista gera uma única leitura com as mesmas chaves de
    ``flatten_payload``, preservando o comportamento anterior.
    """
    if isinstance(payload, (dict, list)):
        rows = _expand_tree(payload)
    else:
        rows = [{"value": payload}]

    readings: list[dict] = []
    for row in rows[:MAX_READINGS_PER_PAYLOAD]:
        if not row:
            continue
        readings.append(
            {
                "t": _reading_timestamp(row, received_at),
                "v": row,
            }
        )
    return readings


def readings_for_source(
    source: TelemetrySource,
    start=None,
    end=None,
    limit_messages: int = MAX_MESSAGES_FOR_READINGS,
) -> list[dict]:  # noqa: ANN001
    """Histórico do ativo expandido em leituras ordenadas pelo horário da leitura."""
    messages = query_messages(source, start, end).order_by("received_at")[:limit_messages]
    readings: list[dict] = []
    for message in messages:
        readings.extend(expand_readings(message.payload, message.received_at))
    readings.sort(key=lambda item: item["t"])
    return readings


def numeric_dataset(readings: list[dict], variables: list[str] | None = None) -> dict:
    """Leituras numéricas (sem booleanos) para treino/gráfico."""
    selected = set(variables or [])
    result = []
    names: set[str] = set()
    for reading in readings:
        values = {
            name: float(value)
            for name, value in reading["v"].items()
            if is_number(value) and (not selected or name in selected)
        }
        if not values:
            continue
        names.update(values)
        result.append({"t": reading["t"].isoformat(), "v": values})
    return {"readings": result, "variables": sorted(names)}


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
    """Variáveis do período, incluindo as que estão dentro de listas.

    Cada item traz ``name`` (caminho completo), ``label`` (último nível),
    ``group`` (nível do JSON), ``numeric``, ``textual`` e ``count``.
    """
    messages = query_messages(source, start, end).order_by("received_at")[
        :MAX_MESSAGES_FOR_VARIABLES
    ]
    stats: dict[str, dict] = {}
    for message in messages:
        for reading in expand_readings(message.payload, message.received_at):
            for path, value in reading["v"].items():
                entry = stats.setdefault(
                    path,
                    {
                        "name": path,
                        "label": variable_label(path),
                        "group": variable_group(path),
                        "numeric": False,
                        "textual": False,
                        "count": 0,
                    },
                )
                entry["count"] += 1
                if is_number(value):
                    entry["numeric"] = True
                elif isinstance(value, str):
                    entry["textual"] = True
    return sorted(stats.values(), key=lambda item: (not item["numeric"], item["name"]))


def series(
    source: TelemetrySource,
    variable: str,
    start=None,
    end=None,
    limit: int = MAX_SERIES_POINTS,
) -> dict:  # noqa: ANN001
    """Série da variável, com um ponto por leitura e horário da leitura.

    A mesma leitura pode chegar em mais de uma mensagem: nesse caso vale a
    última que tiver valor. Lacunas são preservadas (sem interpolação).
    """
    readings = readings_for_source(source, start, end)
    values_by_time: dict[datetime, float | None] = {}
    found = False
    numeric_found = False

    for reading in readings:
        timestamp = reading["t"]
        raw = reading["v"].get(variable)
        if variable in reading["v"]:
            found = True
            if is_number(raw):
                numeric_found = True
        value = float(raw) if is_number(raw) else None
        if timestamp in values_by_time:
            previous = values_by_time[timestamp]
            if value is None and previous is not None:
                continue
        values_by_time[timestamp] = value

    points = [
        {"timestamp": timestamp.isoformat(), "value": value}
        for timestamp, value in sorted(values_by_time.items())
    ][-limit:]

    base = {
        "variable": variable,
        "label": variable_label(variable),
        "group": variable_group(variable),
        "readings": len(readings),
    }
    if not found:
        return {
            **base,
            "numeric": False,
            "points": [],
            "gaps": 0,
            "message": f"A variável '{variable}' não foi encontrada no período.",
        }
    if not numeric_found:
        return {
            **base,
            "numeric": False,
            "points": [],
            "gaps": len(points),
            "message": "A variável selecionada não é numérica e não pode ser plotada.",
        }
    return {
        **base,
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
