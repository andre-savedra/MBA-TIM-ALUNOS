from __future__ import annotations

import io
import json
import random
import zipfile
from datetime import timedelta

import pytest
from django.utils import timezone

from apps.maintenance.models import MaintenanceOrder, OrderEvent
from apps.ml import engine
from apps.ml.models import AnomalyEvent, AnomalyModel
from apps.ml.services import evaluate_message
from apps.telemetry.models import TelemetryMessage
from apps.telemetry.services import available_variables, expand_readings, ingest_message
from tests.factories import TelemetrySourceFactory

BASE = "/api/v1/ml/"
VARS = ["data[].data.surfaceTemperature", "data[].data.velX", "data[].data.velY"]


def mfm_payload(instant, temp=45.0, vel=2.0, sensor="0cdf340984cbae93dcc4d193"):
    """Envelope igual ao do simulador MFM publicado pelo Node-RED."""

    return {
        "sensorId": sensor,
        "deviceId": "300000000000000000000002",
        "data": [
            {
                "timestamp": instant.isoformat().replace("+00:00", "Z"),
                "data": {
                    "surfaceTemperature": temp,
                    "velX": vel,
                    "velY": vel,
                    "fundamentalFrequency": 60,
                    "status": True,
                    "gatewayId": "gateway-simulado",
                },
            }
        ],
    }


def normal_readings(n=300, seed=7):
    rnd = random.Random(seed)
    start = timezone.now() - timedelta(minutes=n + 10)
    rows = []
    for i in range(n):
        rows.append(
            {
                "t": (start + timedelta(minutes=i)).isoformat(),
                "v": {
                    VARS[0]: rnd.uniform(40, 55),
                    VARS[1]: rnd.uniform(1, 3),
                    VARS[2]: rnd.uniform(1, 3),
                },
            }
        )
    return rows


# ----------------------------------------------------------- telemetria
def test_variaveis_aninhadas_do_mfm_e_serie_por_leitura(auth_client, admin):
    source = TelemetrySourceFactory()
    now = timezone.now()
    payload = mfm_payload(now - timedelta(minutes=2), temp=41.5)
    payload["data"].append(mfm_payload(now - timedelta(minutes=1), temp=42.5)["data"][0])
    TelemetryMessage.objects.create(
        source=source, topic=source.topic, payload=payload, status="accepted"
    )
    names = {item["name"]: item for item in available_variables(source)}
    assert names["data[].data.surfaceTemperature"]["numeric"] is True
    assert names["data[].data.surfaceTemperature"]["group"] == "data[].data"
    assert names["data[].data.surfaceTemperature"]["label"] == "surfaceTemperature"
    assert "data" not in names  # a lista não aparece mais como variável opaca

    body = (
        auth_client(admin)
        .get(
            f"/api/v1/telemetry/sources/{source.id}/series/",
            {"variable": "data[].data.surfaceTemperature"},
        )
        .json()
    )
    assert body["numeric"] is True
    assert [p["value"] for p in body["points"]] == [41.5, 42.5]
    # O instante do ponto é o da leitura, não o da chegada da mensagem.
    assert body["points"][0]["timestamp"].startswith(
        (now - timedelta(minutes=2)).strftime("%Y-%m-%dT%H:%M")
    )


def test_expand_readings_sem_lista_preserva_formato_antigo():
    instant = timezone.now()
    rows = expand_readings({"motor": {"rpm": 1800}, "tags": [1, 2]}, instant)
    assert rows == [(instant, {"motor.rpm": 1800, "tags": [1, 2]})]


# --------------------------------------------------------------- motor
def test_treino_detecta_falhas_marcadas_e_descarta_constante():
    rows = normal_readings()
    for row in rows[150:155]:
        row["v"][VARS[0]] = 75.0
        row["v"][VARS[1]] = 6.0
    for row in rows:
        row["v"]["const"] = 60
    marks = [row["t"] for row in rows[150:155]]
    result = engine.fit(rows, VARS + ["const"], marks, persistence=3)
    metrics = result["metrics"]
    assert metrics["detected_failures"] == 5
    assert metrics["false_alarms"] == 0
    assert metrics["historical_orders"] == 1
    assert [d["variable"] for d in metrics["dropped_variables"]] == ["const"]
    assert len(result["scores"]) == 300


def test_treino_exige_leituras_suficientes():
    with pytest.raises(ValueError):
        engine.fit(normal_readings(10), VARS, [], 3)


# ------------------------------------------------------------------ API
def _train(client, source, **extra):
    body = {
        "name": "Detector compressor",
        "asset": str(source.asset_id),
        "source": str(source.id),
        "data_origin": "historico",
        "variables": VARS,
        "failures": [],
        "persistence": 3,
        "readings": normal_readings(),
    }
    body.update(extra)
    return client.post(f"{BASE}models/", body, format="json")


def test_api_treino_e_permissoes(auth_client, admin, operator):
    source = TelemetrySourceFactory()
    response = _train(auth_client(admin), source)
    assert response.status_code == 201, response.json()
    body = response.json()
    assert body["params"]["method"] == "rms-z-v1"
    assert len(body["scores"]) == 300
    assert body["deployment"] == "none"
    assert _train(auth_client(operator), source).status_code == 403


def test_dataset_do_historico_e_importacao(auth_client, admin):
    source = TelemetrySourceFactory()
    now = timezone.now()
    for i in range(3):
        TelemetryMessage.objects.create(
            source=source,
            topic=source.topic,
            payload=mfm_payload(now - timedelta(minutes=3 - i), temp=40 + i),
            status="accepted",
        )
    client = auth_client(admin)
    body = client.get(f"{BASE}sources/{source.id}/dataset/").json()
    assert body["count"] == 3
    names = [item["name"] for item in body["variables"]]
    assert "data[].data.surfaceTemperature" in names
    assert "data[].data.status" not in names  # booleano não entra no treino

    envelope = mfm_payload(now)
    envelope["data"] = [mfm_payload(now + timedelta(minutes=i))["data"][0] for i in range(25)]
    upload = io.BytesIO(json.dumps(envelope).encode())
    upload.name = "medicoes.json"
    imported = client.post(f"{BASE}dataset/import/", {"file": upload}, format="multipart").json()
    assert imported["count"] == 25

    broken = io.BytesIO(b"{nao e json")
    broken.name = "x.json"
    response = client.post(f"{BASE}dataset/import/", {"file": broken}, format="multipart")
    assert response.status_code == 400


def test_background_abre_uma_ordem_por_episodio(
    auth_client, admin, django_capture_on_commit_callbacks
):
    source = TelemetrySourceFactory()
    client = auth_client(admin)
    model_id = _train(client, source).json()["id"]
    response = client.post(
        f"{BASE}models/{model_id}/deploy/", {"deployment": "background"}, format="json"
    )
    assert response.status_code == 200

    start = timezone.now()
    temps = [45, 46, 90, 91, 92, 93, 44]
    with django_capture_on_commit_callbacks(execute=True):
        for i, temp in enumerate(temps):
            ingest_message(
                source.topic,
                json.dumps(mfm_payload(start + timedelta(minutes=i), temp=temp, vel=2.0)),
            )
    model = AnomalyModel.objects.get(pk=model_id)
    assert model.readings_evaluated == len(temps)
    assert model.last_status == "ok"
    orders = MaintenanceOrder.objects.filter(asset=source.asset)
    assert orders.count() == 1  # a 4ª anomalia seguida não abre outra ordem
    order = orders.get()
    assert order.priority == "alta"
    assert "Detector de anomalias" in order.description
    assert AnomalyEvent.objects.filter(model=model).count() == 1

    # Mensagem repetida (mesmo instante) não reavalia nem duplica.
    assert evaluate_message(TelemetryMessage.objects.order_by("-received_at").first().pk) == 0

    # Novo episódio com a ordem ainda aberta vira anotação, não nova ordem.
    later = start + timedelta(minutes=20)
    with django_capture_on_commit_callbacks(execute=True):
        for i in range(3):
            ingest_message(
                source.topic, json.dumps(mfm_payload(later + timedelta(minutes=i), temp=95))
            )
    assert MaintenanceOrder.objects.filter(asset=source.asset).count() == 1
    assert OrderEvent.objects.filter(order=order, event_type="note").count() == 1


def test_pacote_edge_heartbeat_e_anomalia(auth_client, admin, settings, tmp_path, api_client):
    (tmp_path / "cmms-edge-windows-amd64.exe").write_bytes(b"MZ-fake")
    settings.ML_EDGE_DIST_DIR = tmp_path
    source = TelemetrySourceFactory()
    client = auth_client(admin)
    model_id = _train(client, source).json()["id"]
    client.post(
        f"{BASE}models/{model_id}/deploy/",
        {"deployment": "edge", "edge_broker_url": "mqtt://127.0.0.1:1883", "edge_topic": "x/y"},
        format="json",
    )
    response = client.post(
        f"{BASE}models/{model_id}/edge-package/",
        {"system": "windows", "cmms_url": "http://127.0.0.1:8000"},
        format="json",
    )
    assert response.status_code == 200
    archive = zipfile.ZipFile(io.BytesIO(response.content))
    names = archive.namelist()
    assert any(name.endswith("CMMS-Edge-Detector.exe") for name in names)
    config = json.loads(archive.read(next(n for n in names if n.endswith("config.json"))))
    assert config["topic"] == "x/y" and config["params"]["method"] == "rms-z-v1"
    key = config["api_key"]

    edge = api_client
    edge.force_authenticate(user=None)
    beat = edge.post(
        f"{BASE}edge/heartbeat/",
        {
            "model_id": model_id,
            "broker_connected": True,
            "messages_received": 5,
            "last_status": "ok",
            "last_score": 0.8,
        },
        format="json",
        HTTP_X_API_KEY=key,
    )
    assert beat.status_code == 200, beat.json()
    assert beat.json()["active"] is True

    anomaly = edge.post(
        f"{BASE}edge/anomaly/",
        {
            "model_id": model_id,
            "reading_at": timezone.now().isoformat(),
            "score": 4.2,
            "contributions": [{"variable": VARS[0], "z": 5.1, "value": 90}],
            "host": "PC-LAB-01",
        },
        format="json",
        HTTP_X_API_KEY=key,
    )
    assert anomaly.status_code == 201, anomaly.json()
    assert anomaly.json()["order_created"] is True
    order = MaintenanceOrder.objects.get(asset=source.asset)
    assert "PC-LAB-01" in order.description

    # Chave sem permissão e chave antiga após novo download.
    assert edge.post(
        f"{BASE}edge/heartbeat/",
        {"model_id": model_id, "broker_connected": True},
        format="json",
        HTTP_X_API_KEY="errada",
    ).status_code in (401, 403)
    client = auth_client(admin)  # o mesmo APIClient; volta a ser o admin
    again = client.post(
        f"{BASE}models/{model_id}/edge-package/", {"system": "windows"}, format="json"
    )
    assert again.status_code == 200
    edge.force_authenticate(user=None)
    assert edge.post(
        f"{BASE}edge/heartbeat/",
        {"model_id": model_id, "broker_connected": True},
        format="json",
        HTTP_X_API_KEY=key,
    ).status_code in (401, 403)


def test_edge_recusa_quando_modelo_nao_esta_em_edge(
    auth_client, admin, settings, tmp_path, api_client
):
    (tmp_path / "cmms-edge-darwin-universal").write_bytes(b"\xca\xfe\xba\xbe")
    settings.ML_EDGE_DIST_DIR = tmp_path
    source = TelemetrySourceFactory()
    client = auth_client(admin)
    model_id = _train(client, source).json()["id"]
    response = client.post(
        f"{BASE}models/{model_id}/edge-package/", {"system": "mac"}, format="json"
    )
    key = json.loads(
        zipfile.ZipFile(io.BytesIO(response.content)).read(
            next(
                n
                for n in zipfile.ZipFile(io.BytesIO(response.content)).namelist()
                if n.endswith("config.json")
            )
        )
    )["api_key"]
    deployed = client.post(
        f"{BASE}models/{model_id}/deploy/", {"deployment": "background"}, format="json"
    )
    assert deployed.status_code == 200
    api_client.force_authenticate(user=None)
    refused = api_client.post(
        f"{BASE}edge/anomaly/",
        {"model_id": model_id, "reading_at": timezone.now().isoformat(), "score": 9},
        format="json",
        HTTP_X_API_KEY=key,
    )
    assert refused.status_code == 409
    assert MaintenanceOrder.objects.count() == 0
