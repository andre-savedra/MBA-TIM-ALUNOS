"""Regras de negócio do detector de anomalias: dados, treino, implantação e ordens."""

from __future__ import annotations

import json
import logging
from pathlib import Path

from django.conf import settings
from django.db import transaction
from django.db.models import Q
from django.utils import timezone
from rest_framework.exceptions import ValidationError

from apps.maintenance.models import OPEN_STATUSES, MaintenanceOrder, OrderEvent
from apps.maintenance.services import create_request
from apps.ml import engine
from apps.ml.models import AnomalyDetector, AnomalyEvent
from apps.telemetry.models import TelemetryMessage, TelemetrySource
from apps.telemetry.services import (
    available_variables,
    expand_readings,
    is_number,
    numeric_dataset,
    readings_for_source,
)

logger = logging.getLogger(__name__)

MAX_IMPORT_BYTES = 25 * 1024 * 1024
SERVICE_USER_EMAIL = "detector-anomalias@cmms.local"


# --------------------------------------------------------------------- usuários
def service_user():
    """Usuário de serviço dedicado, sem senha utilizável."""
    from apps.accounts.models import User

    user, created = User.objects.get_or_create(
        email=SERVICE_USER_EMAIL,
        defaults={
            "first_name": "Detector de anomalias",
            "last_name": "(IA)",
            "role": User.Role.OPERADOR,
            "is_service_account": True,
            "is_active": True,
        },
    )
    if created or user.has_usable_password():
        user.set_unusable_password()
        user.save(update_fields=["password"])
    return user


# ----------------------------------------------------------------------- dados
def _variables_from_readings(readings: list[dict]) -> list[dict]:
    stats: dict[str, dict] = {}
    for reading in readings:
        for name, value in (reading.get("v") or {}).items():
            entry = stats.setdefault(
                name,
                {
                    "name": name,
                    "label": name.rsplit(".", 1)[-1].replace("[]", ""),
                    "group": _group(name),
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


def _group(path: str) -> str:
    if "." not in path:
        return "Raiz da mensagem"
    prefix = path.rsplit(".", 1)[0]
    return " › ".join(segment.replace("[]", "[ ]") for segment in prefix.split("."))


def _engine_readings(rows) -> list[dict]:  # noqa: ANN001
    """Normaliza leituras vindas do frontend/importação para ``{t, v}`` numérico."""
    normalized: list[dict] = []
    for row in rows or []:
        values = {
            str(name): float(value)
            for name, value in (row.get("v") or {}).items()
            if is_number(value)
        }
        if not values or row.get("t") is None:
            continue
        normalized.append({"t": row["t"], "v": values})
    return normalized


def dataset_from_source(source: TelemetrySource, start=None, end=None) -> dict:  # noqa: ANN001
    readings = readings_for_source(source, start, end)
    numeric = numeric_dataset(readings)
    variables = [item for item in available_variables(source, start, end) if item["numeric"]]
    return {
        "source": {"id": str(source.id), "topic": source.topic},
        "asset": {
            "id": str(source.asset_id),
            "name": source.asset.name,
            "code": source.asset.code,
        },
        "readings": numeric["readings"],
        "variables": variables,
        "count": len(numeric["readings"]),
        "range": {
            "start": start.isoformat() if start else None,
            "end": end.isoformat() if end else None,
        },
    }


def _extract_import_readings(document) -> list[dict]:  # noqa: ANN001
    """Aceita envelope MFM, lista de envelopes/leituras e export do CMMS."""
    readings: list[dict] = []

    def add_payload(payload, received_at=None):  # noqa: ANN001
        readings.extend(expand_readings(payload, received_at))

    if isinstance(document, dict) and isinstance(document.get("readings"), list):
        for row in document["readings"]:
            if isinstance(row, dict) and row.get("t") is not None:
                readings.append({"t": engine.parse_time(row["t"]), "v": row.get("v") or {}})
        return readings

    if isinstance(document, dict) and isinstance(document.get("messages"), list):
        for message in document["messages"]:
            if not isinstance(message, dict):
                continue
            received = message.get("received_at")
            add_payload(
                message.get("payload"),
                engine.parse_time(received) if received else None,
            )
        return readings

    if isinstance(document, dict) and isinstance(document.get("data"), list):
        add_payload(document)
        return readings

    if isinstance(document, list):
        if document and all(
            isinstance(item, dict) and "t" in item and "v" in item for item in document
        ):
            for row in document:
                readings.append({"t": engine.parse_time(row["t"]), "v": row.get("v") or {}})
            return readings
        for item in document:
            if isinstance(item, dict) and isinstance(item.get("payload"), dict):
                received = item.get("received_at") or item.get("timestamp")
                add_payload(item["payload"], engine.parse_time(received) if received else None)
            elif isinstance(item, dict):
                add_payload(item)
        return readings

    raise ValidationError({"file": "Formato não reconhecido. Envie o JSON da telemetria."})


def import_dataset(upload) -> dict:  # noqa: ANN001
    if upload is None:
        raise ValidationError({"file": "Envie um arquivo JSON."})
    if upload.size > MAX_IMPORT_BYTES:
        raise ValidationError({"file": "O arquivo deve ter no máximo 25 MB."})
    try:
        text = upload.read().decode("utf-8")
    except UnicodeDecodeError as exc:
        raise ValidationError({"file": "O arquivo precisa estar em UTF-8."}) from exc
    try:
        document = json.loads(text)
    except json.JSONDecodeError as exc:
        raise ValidationError({"file": f"JSON inválido: {exc.msg}."}) from exc
    return import_document(document)


def import_document(document) -> dict:  # noqa: ANN001
    """Normaliza um documento já decodificado (upload ou corpo JSON)."""
    expanded = _extract_import_readings(document)
    numeric = numeric_dataset(expanded)
    if not numeric["readings"]:
        raise ValidationError({"file": "O arquivo não contém leituras numéricas."})
    return {
        "readings": numeric["readings"],
        "variables": _variables_from_readings(expanded),
        "count": len(numeric["readings"]),
        "range": {
            "start": numeric["readings"][0]["t"],
            "end": numeric["readings"][-1]["t"],
        },
    }


# ---------------------------------------------------------------------- treino
@transaction.atomic
def train_detector(
    *,
    user,
    name: str,
    asset,
    source=None,
    origin: str = "history",
    variables: list[str],
    failures_marked: list[str] | None = None,
    persistence: int = 3,
    max_gap_minutes: int = 30,
    readings=None,
    start=None,
    end=None,
) -> AnomalyDetector:
    if readings:
        training_readings = _engine_readings(readings)
    elif source is not None:
        training_readings = numeric_dataset(readings_for_source(source, start, end))["readings"]
    else:
        raise ValidationError(
            {"readings": "Envie as leituras ou informe uma fonte com período para o histórico."}
        )

    try:
        result = engine.train(
            training_readings,
            variables,
            failures_marked or [],
            persistence=persistence,
            max_gap_minutes=max_gap_minutes,
        )
    except ValueError as exc:
        raise ValidationError({"detail": str(exc)}) from exc

    detector = AnomalyDetector.objects.create(
        name=name.strip()[:120] or f"Detector {asset.code}",
        asset=asset,
        source=source,
        origin=origin if origin in AnomalyDetector.Origin.values else "history",
        variables=list(variables),
        params=result["params"],
        metrics=result["metrics"],
        failures_marked=list(failures_marked or []),
        persistence=max(1, int(persistence)),
        max_gap_minutes=max(1, int(max_gap_minutes)),
        created_by=user,
    )
    return detector


# ------------------------------------------------------------------ implantação
def normalize_broker_url(value: str | None) -> str:
    """Aceita ``host:porta`` (TCP) e completa com o esquema ``mqtt://``."""
    raw = (value or "").strip()
    if not raw:
        return ""
    if "://" in raw:
        return raw
    return f"mqtt://{raw}"


def deploy_detector(
    detector: AnomalyDetector,
    *,
    deployment: str,
    persistence: int | None = None,
    max_gap_minutes: int | None = None,
    edge: dict | None = None,
) -> AnomalyDetector:
    if deployment not in AnomalyDetector.Deployment.values:
        raise ValidationError({"deployment": "Modo de implantação inválido."})

    if deployment == AnomalyDetector.Deployment.EDGE:
        from apps.telemetry.mqtt_manager import parse_broker_url

        broker_url = normalize_broker_url(
            (edge or {}).get("broker_url") or detector.edge_broker_url
        )
        topic = (edge or {}).get("topic") or detector.edge_topic
        if not broker_url or not topic:
            raise ValidationError(
                {"edge": "Informe o broker local (host:porta) e o tópico para o modo edge."}
            )
        try:
            parse_broker_url(broker_url)
        except ValueError as exc:
            raise ValidationError({"edge": str(exc)}) from exc
        detector.edge_broker_url = broker_url
        detector.edge_topic = topic.strip()

    detector.deployment = deployment
    if persistence is not None:
        detector.persistence = max(1, int(persistence))
    if max_gap_minutes is not None:
        detector.max_gap_minutes = max(1, int(max_gap_minutes))
    detector.consecutive = 0
    detector.last_status = ""
    detector.save()
    return detector


def rotate_edge_key(detector: AnomalyDetector, actor):  # noqa: ANN001, ANN201
    """Gera uma chave nova com escopo ``ml:edge`` e revoga a anterior."""
    from apps.api_keys.models import ApiKey

    previous = detector.edge_api_key
    if previous is not None and not previous.is_revoked:
        previous.revoked_at = timezone.now()
        previous.revoked_by = actor
        previous.save(update_fields=["revoked_at", "revoked_by"])
    key, raw = ApiKey.generate(
        name=f"Edge · {detector.name}",
        service_user=service_user(),
        scopes=["ml:edge"],
        created_by=actor,
    )
    detector.edge_api_key = key
    detector.save(update_fields=["edge_api_key", "updated_at"])
    return key, raw


def public_base_url(request) -> str:  # noqa: ANN001
    configured = getattr(settings, "CMMS_PUBLIC_BASE_URL", "")
    if configured:
        return configured.rstrip("/")
    return request.build_absolute_uri("/").rstrip("/")


def build_edge_package(
    detector: AnomalyDetector, *, system: str, base_url: str, raw_key: str
) -> bytes:
    """Monta o .zip do app edge com executável, config.json e LEIA-ME."""
    import io
    import zipfile

    from apps.ml import engine as engine_module

    dist = Path(getattr(settings, "ML_EDGE_DIST_DIR", ""))
    mapping = {
        "windows": ("cmms-edge-windows-amd64.exe", "cmms-edge.exe"),
        "mac": ("cmms-edge-macos-universal", "cmms-edge"),
    }
    if system not in mapping:
        raise ValidationError({"system": "Sistema inválido. Use 'windows' ou 'mac'."})
    source_name, target_name = mapping[system]
    binary = dist / source_name
    if not binary.exists():
        raise ValidationError(
            {
                "detail": (
                    "Pacote edge indisponível: o executável não foi compilado nesta "
                    "instalação. Rode a compilação em CMMS/edge (build.ps1) e tente novamente."
                )
            }
        )

    config = {
        "cmms_base_url": base_url,
        "api_key": raw_key,
        "model_id": str(detector.id),
        "model_name": detector.name,
        "asset_name": detector.asset.name,
        "asset_code": detector.asset.code,
        "broker_url": detector.edge_broker_url,
        "topic": detector.edge_topic,
        "persistence": detector.persistence,
        "max_gap_minutes": detector.max_gap_minutes,
        "panel_port": 8765,
        "model": {
            "method": engine_module.METHOD,
            "threshold": detector.threshold,
            "stats": (detector.params or {}).get("stats", {}),
            "persistence": detector.persistence,
            "max_gap_minutes": detector.max_gap_minutes,
        },
    }
    readme = (
        "CMMS-SENAI · Detector de anomalias (edge)\n"
        "=========================================\n\n"
        f"Modelo: {detector.name}\nAtivo: {detector.asset.name} ({detector.asset.code})\n\n"
        "1. Dê dois cliques no executável (cmms-edge).\n"
        "2. O painel abre em http://127.0.0.1:8765 e mostra a conexão com o CMMS,\n"
        "   o broker local, se está recebendo dados e o último score.\n"
        "3. Broker, tópico e URL do CMMS podem ser alterados no próprio painel.\n\n"
        "Windows: se aparecer o SmartScreen, use 'Mais informações > Executar assim mesmo'.\n"
        "macOS: sem certificado de desenvolvedor, libere em Ajustes > Privacidade e\n"
        "Segurança > 'Abrir mesmo assim', ou rode:\n"
        "  xattr -dr com.apple.quarantine <pasta-do-app>\n"
    )

    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        info = zipfile.ZipInfo(target_name)
        info.external_attr = 0o755 << 16
        info.compress_type = zipfile.ZIP_DEFLATED
        archive.writestr(info, binary.read_bytes())
        archive.writestr("config.json", json.dumps(config, indent=2, ensure_ascii=False))
        archive.writestr("LEIA-ME.txt", readme)
    return buffer.getvalue()


# ---------------------------------------------------------------------- ordens
def _format_contributions(contributions: list[dict]) -> str:
    lines = []
    for item in contributions[:3]:
        lines.append(
            f"  - {item['variable']}: valor {float(item['value']):.3f}, z = {float(item['z']):.2f}"
        )
    return "\n".join(lines) if lines else "  - (sem variáveis presentes na leitura)"


def _order_description(detector: AnomalyDetector, event: AnomalyEvent) -> str:
    origin = "CMMS (background)"
    if event.origin == AnomalyEvent.Origin.EDGE:
        origin = f"App edge ({event.hostname or 'computador não identificado'})"
    return (
        f"Anomalia detectada automaticamente pelo detector '{detector.name}' "
        f"no ativo {detector.asset.name} ({detector.asset.code}).\n\n"
        f"{detector.persistence} leituras anômalas seguidas.\n"
        f"Leitura: {event.reading_at.isoformat()}\n"
        f"Score: {event.score:.3f} (limiar {event.threshold:.3f})\n\n"
        f"Variáveis que mais se afastaram do normal:\n"
        f"{_format_contributions(event.contributions)}\n\n"
        f"Origem: {origin}.\n"
        "Orientação: verificar o ativo e confirmar ou descartar a anomalia."
    )


@transaction.atomic
def record_anomaly(
    detector: AnomalyDetector,
    *,
    reading_at,
    score: float,
    threshold: float,
    contributions: list[dict] | None,
    origin: str,
    hostname: str = "",
) -> dict:
    """Registra o episódio (idempotente) e abre ou anota a ordem de manutenção."""
    event, created = AnomalyEvent.objects.get_or_create(
        detector=detector,
        reading_at=engine.parse_time(reading_at),
        defaults={
            "score": float(score),
            "threshold": float(threshold),
            "contributions": contributions or [],
            "origin": origin,
            "hostname": hostname or "",
        },
    )
    if not created:
        return {
            "event": event,
            "order": event.order,
            "order_created": False,
            "duplicate": True,
        }

    open_event = (
        AnomalyEvent.objects.filter(detector=detector, order__status__in=OPEN_STATUSES)
        .select_related("order")
        .order_by("-created_at")
        .first()
    )

    order_created = False
    if open_event is not None and open_event.order is not None:
        order = open_event.order
        OrderEvent.objects.create(
            order=order,
            event_type=OrderEvent.Type.NOTE,
            note=(
                f"Novo episódio de anomalia do detector '{detector.name}' "
                f"em {event.reading_at.isoformat()} (score {event.score:.3f} ≥ "
                f"{event.threshold:.3f}; origem {origin})."
            ),
            metadata={"anomaly_event": str(event.id)},
        )
    else:
        order = create_request(
            asset=detector.asset,
            description=_order_description(detector, event),
            priority=MaintenanceOrder.Priority.ALTA,
            user=service_user(),
            status=MaintenanceOrder.Status.SOLICITADA,
        )
        order_created = True

    event.order = order
    event.order_created = order_created
    event.save(update_fields=["order", "order_created"])
    return {
        "event": event,
        "order": order,
        "order_created": order_created,
        "duplicate": False,
    }


# ---------------------------------------------------------- avaliação contínua
def _score_values(values: dict, stats: dict) -> dict:
    return {
        name: float(value) for name, value in values.items() if name in stats and is_number(value)
    }


def evaluate_readings(
    detector: AnomalyDetector, readings: list[dict], origin: str, hostname: str = ""
) -> dict:
    """Aplica o modelo às leituras em ordem, atualizando o estado do detector."""
    stats = (detector.params or {}).get("stats") or {}
    threshold = detector.threshold
    if not stats or not threshold:
        return {"evaluated": 0, "episodes": 0}

    state = {
        "last_reading_at": detector.last_reading_at.isoformat()
        if detector.last_reading_at
        else None,
        "consecutive": detector.consecutive,
        "evaluated": detector.evaluated,
        "last_score": detector.last_score,
        "last_status": detector.last_status,
    }
    episodes = 0
    for reading in sorted(readings, key=lambda entry: entry["t"]):
        values = _score_values(reading["v"], stats)
        result = engine.compute_score(values, stats)
        step = engine.sequence_step(
            state,
            result["score"],
            threshold,
            reading["t"],
            detector.persistence,
            detector.max_gap_minutes,
        )
        if step["ignored"]:
            continue
        state = step["state"]
        if step["episode"]:
            episodes += 1
            try:
                record_anomaly(
                    detector,
                    reading_at=reading["t"],
                    score=result["score"] or 0.0,
                    threshold=threshold,
                    contributions=result["contributions"],
                    origin=origin,
                    hostname=hostname,
                )
            except Exception:  # noqa: BLE001 - nunca derruba a ingestão
                logger.exception("Falha ao registrar episódio de anomalia.")

    detector.last_reading_at = (
        engine.parse_time(state["last_reading_at"]) if state.get("last_reading_at") else None
    )
    detector.consecutive = int(state.get("consecutive") or 0)
    detector.evaluated = int(state.get("evaluated") or 0)
    detector.last_score = state.get("last_score")
    detector.last_status = state.get("last_status") or ""
    detector.save(
        update_fields=[
            "last_reading_at",
            "consecutive",
            "evaluated",
            "last_score",
            "last_status",
            "updated_at",
        ]
    )
    return {"evaluated": detector.evaluated, "episodes": episodes}


def evaluate_message(message: TelemetryMessage) -> None:
    """Gancho do background: avalia a mensagem nos modelos ativos daquela fonte."""
    if message.status != TelemetryMessage.Status.ACCEPTED or message.source_id is None:
        return
    detectors = list(
        AnomalyDetector.objects.filter(deployment=AnomalyDetector.Deployment.BACKGROUND)
        .filter(
            Q(source_id=message.source_id)
            | Q(source__isnull=True, asset_id=message.source.asset_id)
        )
        .select_related("asset")
    )
    if not detectors:
        return
    readings = expand_readings(message.payload, message.received_at)
    for detector in detectors:
        try:
            evaluate_readings(detector, readings, origin=AnomalyEvent.Origin.BACKGROUND)
        except Exception:  # noqa: BLE001 - avaliação nunca derruba a ingestão
            logger.exception("Falha ao avaliar mensagem no detector %s", detector.pk)
