"""Regras do detector: dataset, persistência, abertura de ordens e pacote edge."""

from __future__ import annotations

import io
import json
import logging
import zipfile
from datetime import timedelta
from pathlib import Path

from django.conf import settings
from django.db import transaction
from django.utils import timezone

from apps.ml.engine import score
from apps.ml.models import AnomalyEvent, AnomalyModel
from apps.telemetry.services import expand_readings, is_number, variable_group

logger = logging.getLogger(__name__)

SERVICE_EMAIL = "detector-ia@cmms.local"
MAX_DATASET_READINGS = 20000
EDGE_SCOPE = "ml:edge"


# ----------------------------------------------------------------- dataset
def dataset_from_messages(messages) -> dict:  # noqa: ANN001
    """Converte mensagens (ou envelopes importados) em leituras numéricas."""

    by_instant: dict = {}
    for received_at, payload in messages:
        if not isinstance(payload, dict):
            continue
        for instant, row in expand_readings(payload, received_at):
            values = {key: value for key, value in row.items() if is_number(value)}
            if values:
                by_instant.setdefault(instant, {}).update(values)
    ordered = sorted(by_instant.items())[-MAX_DATASET_READINGS:]
    counts: dict[str, int] = {}
    for _, values in ordered:
        for key in values:
            counts[key] = counts.get(key, 0) + 1
    variables = []
    for name, count in sorted(counts.items()):
        group, label = variable_group(name)
        variables.append({"name": name, "group": group, "label": label, "count": count})
    return {
        "readings": [{"t": instant.isoformat(), "v": values} for instant, values in ordered],
        "variables": variables,
        "count": len(ordered),
    }


def dataset_from_import(document) -> dict:  # noqa: ANN001
    """Aceita o JSON exportado do MFM/CMMS em qualquer uma das formas usuais.

    - envelope ``{"sensorId": ..., "data": [...]}`` (formato do MFM e do MQTT);
    - lista de envelopes ou de leituras;
    - histórico do CMMS: itens com ``payload`` e ``received_at``.
    """

    now = timezone.now()
    items = document if isinstance(document, list) else [document]
    messages = []
    for item in items:
        if isinstance(item, dict) and isinstance(item.get("payload"), dict):
            received = item.get("received_at")
            moment = now
            if isinstance(received, str):
                from django.utils.dateparse import parse_datetime

                moment = parse_datetime(received.replace("Z", "+00:00")) or now
            messages.append((moment, item["payload"]))
        elif isinstance(item, dict):
            messages.append((now, item))
    result = dataset_from_messages(messages)
    if not result["count"]:
        raise ValueError(
            "Nenhuma leitura numérica encontrada. Use o JSON exportado do MFM ou do CMMS."
        )
    return result


# ------------------------------------------------------------ usuário/ordem
def service_user():
    from apps.accounts.models import User

    user = User.objects.filter(email=SERVICE_EMAIL).first()
    if user:
        return user
    user = User.objects.create_user(
        email=SERVICE_EMAIL,
        password=None,
        first_name="Detector",
        last_name="de anomalias (IA)",
        role=User.Role.OPERADOR,
        is_service_account=True,
    )
    user.set_unusable_password()
    user.save(update_fields=["password"])
    return user


def _describe(model: AnomalyModel, instant, result: dict, origin: str, host: str) -> str:
    top = ", ".join(
        f"{c['variable'].rsplit('.', 1)[-1]} (z={c['z']:+.2f}, valor {c['value']})"
        for c in result.get("contributions", [])[:3]
    )
    where = (
        "app edge" + (f" em {host}" if host else "") if origin == "edge" else "CMMS (background)"
    )
    local = timezone.localtime(instant).strftime("%d/%m/%Y %H:%M:%S")
    return (
        f"[Detector de anomalias] O modelo '{model.name}' detectou {model.persistence} leituras "
        f"anômalas seguidas no ativo {model.asset.name}.\n"
        f"Última leitura: {local} · score {result['score']:.2f} (limiar "
        f"{model.params.get('threshold')}).\n"
        f"Variáveis que mais se afastaram do normal: {top or 'n/d'}.\n"
        f"Origem da detecção: {where}. Verificar o ativo e confirmar ou descartar a anomalia."
    )


@transaction.atomic
def register_episode(model: AnomalyModel, instant, result: dict, origin: str, host: str = ""):
    """Grava o episódio e abre a ordem; se já houver ordem aberta deste modelo, anota nela."""

    from apps.maintenance.models import OPEN_STATUSES, MaintenanceOrder, OrderEvent
    from apps.maintenance.services import create_request

    event, created = AnomalyEvent.objects.get_or_create(
        model=model,
        reading_at=instant,
        defaults={
            "score": result["score"],
            "threshold": model.params.get("threshold", 0),
            "contributions": result.get("contributions", [])[:5],
            "origin": origin,
        },
    )
    if not created:
        return event, event.order, False
    user = service_user()
    open_order = (
        MaintenanceOrder.objects.filter(anomaly_events__model=model, status__in=OPEN_STATUSES)
        .order_by("-created_at")
        .first()
    )
    description = _describe(model, instant, result, origin, host)
    if open_order:
        OrderEvent.objects.create(
            order=open_order,
            actor=user,
            event_type=OrderEvent.Type.NOTE,
            note="Nova detecção enquanto a ordem está aberta.\n" + description,
            metadata={"anomaly_event": str(event.id), "score": result["score"]},
        )
        event.order = open_order
        event.save(update_fields=["order"])
        return event, open_order, False
    order = create_request(
        asset=model.asset,
        description=description,
        priority=MaintenanceOrder.Priority.ALTA,
        user=user,
    )
    event.order = order
    event.order_created = True
    event.save(update_fields=["order", "order_created"])
    logger.info("Detector %s abriu OM-%s para %s", model.id, order.number, model.asset)
    return event, order, True


# ------------------------------------------------------------- avaliação
def evaluate_reading(model: AnomalyModel, instant, values: dict, origin: str = "background"):
    """Aplica o modelo a uma leitura, controla a persistência e abre a ordem."""

    if model.last_reading_at and instant <= model.last_reading_at:
        return None  # leitura repetida ou fora de ordem não reabre episódio
    result = score(model.params, values)
    if result["score"] is None:
        return None
    if model.last_reading_at and instant - model.last_reading_at > timedelta(
        minutes=model.max_gap_minutes
    ):
        model.consecutive = 0
    model.consecutive = model.consecutive + 1 if result["anomaly"] else 0
    model.last_score = result["score"]
    model.last_status = "anomalia" if result["anomaly"] else "ok"
    model.last_reading_at = instant
    model.readings_evaluated += 1
    model.save(
        update_fields=[
            "consecutive",
            "last_score",
            "last_status",
            "last_reading_at",
            "readings_evaluated",
            "updated_at",
        ]
    )
    if result["anomaly"] and model.consecutive == model.persistence:
        register_episode(model, instant, result, origin)
    return result


def evaluate_message(message_id) -> int:  # noqa: ANN001
    """Chamado após cada mensagem aceita: roda os modelos em background da fonte."""

    from apps.telemetry.models import TelemetryMessage

    message = TelemetryMessage.objects.filter(pk=message_id).select_related("source").first()
    if not message or not message.source_id or not isinstance(message.payload, dict):
        return 0
    models = list(
        AnomalyModel.objects.filter(
            source_id=message.source_id, deployment=AnomalyModel.Deployment.BACKGROUND
        ).select_related("asset")
    )
    if not models:
        return 0
    readings = expand_readings(message.payload, message.received_at)
    evaluated = 0
    for model in models:
        for instant, values in sorted(readings, key=lambda item: item[0]):
            if evaluate_reading(model, instant, values) is not None:
                evaluated += 1
    return evaluated


# ------------------------------------------------------------------ edge
def issue_edge_key(model: AnomalyModel, actor) -> str:  # noqa: ANN001
    """Gera uma chave nova (escopo só de edge) e revoga a anterior deste modelo."""

    from apps.api_keys.models import ApiKey

    if model.edge_api_key and not model.edge_api_key.is_revoked:
        model.edge_api_key.revoked_at = timezone.now()
        model.edge_api_key.revoked_by = actor
        model.edge_api_key.save(update_fields=["revoked_at", "revoked_by"])
    key, raw = ApiKey.generate(
        name=f"Edge · {model.name}"[:120],
        scopes=[EDGE_SCOPE],
        service_user=service_user(),
        created_by=actor,
    )
    model.edge_api_key = key
    model.save(update_fields=["edge_api_key", "updated_at"])
    return raw


EDGE_BINARIES = {
    "windows": ("cmms-edge-windows-amd64.exe", "CMMS-Edge-Detector.exe"),
    "mac": ("cmms-edge-darwin-universal", "CMMS-Edge-Detector"),
    "linux": ("cmms-edge-linux-amd64", "CMMS-Edge-Detector"),
}

README_EDGE = """CMMS - Detector de anomalias no edge
=====================================

1. Descompacte esta pasta em qualquer lugar.
2. Dê dois cliques em {exe}.
3. O navegador abre o painel do detector em http://127.0.0.1:{port}
   (se não abrir, digite esse endereço).

Primeira vez:
- Windows: se aparecer "O Windows protegeu o computador", clique em
  "Mais informações" e depois em "Executar assim mesmo".
- Mac: se aparecer "não foi possível verificar o desenvolvedor", abra
  Ajustes do Sistema > Privacidade e Segurança e clique em "Abrir mesmo assim".

No painel, confira o endereço do Mosquitto local e o tópico. Eles podem ser
alterados ali mesmo, sem editar arquivos.

Este pacote contém uma chave de acesso exclusiva deste modelo. Baixar o
pacote de novo no CMMS gera outra chave e invalida esta.
"""


def edge_dist_dir() -> Path:
    return Path(
        getattr(settings, "ML_EDGE_DIST_DIR", Path(__file__).resolve().parent / "edge_dist")
    )


def build_edge_package(model: AnomalyModel, system: str, cmms_url: str, raw_key: str) -> bytes:
    if system not in EDGE_BINARIES:
        raise ValueError("Sistema inválido. Use windows ou mac.")
    source_name, target_name = EDGE_BINARIES[system]
    binary = edge_dist_dir() / source_name
    if not binary.is_file():
        raise FileNotFoundError(f"Executável {source_name} não encontrado em {edge_dist_dir()}.")
    config = {
        "cmms_url": cmms_url.rstrip("/"),
        "api_key": raw_key,
        "model_id": str(model.id),
        "model_name": model.name,
        "asset_name": model.asset.name,
        "asset_code": getattr(model.asset, "code", ""),
        "broker_url": model.edge_broker_url or "mqtt://127.0.0.1:1883",
        "topic": model.edge_topic or (model.source.topic if model.source else ""),
        "persistence": model.persistence,
        "max_gap_minutes": model.max_gap_minutes,
        "params": model.params,
        "ui_port": 8765,
    }
    folder = "CMMS-Edge-" + "".join(
        ch if ch.isalnum() or ch in "-_" else "-" for ch in model.asset.name
    ).strip("-")
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        info = zipfile.ZipInfo(f"{folder}/{target_name}")
        info.external_attr = (0o100755 & 0xFFFF) << 16  # executável no Mac/Linux
        info.compress_type = zipfile.ZIP_DEFLATED
        archive.writestr(info, binary.read_bytes())
        archive.writestr(f"{folder}/config.json", json.dumps(config, indent=2, ensure_ascii=False))
        archive.writestr(
            f"{folder}/LEIA-ME.txt", README_EDGE.format(exe=target_name, port=config["ui_port"])
        )
    return buffer.getvalue()
