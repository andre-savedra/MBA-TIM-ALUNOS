from __future__ import annotations

import io
import json
import zipfile
from datetime import timedelta

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import override_settings
from django.utils import timezone

from apps.api_keys.models import ApiKey
from apps.maintenance.models import MaintenanceOrder
from apps.ml import services
from apps.ml.models import AnomalyDetector, AnomalyEvent
from apps.telemetry.models import TelemetryMessage
from apps.telemetry.services import ingest_message
from tests.factories import AssetFactory, TelemetrySourceFactory

pytestmark = pytest.mark.django_db

ML = "/api/v1/ml"
TEL = "/api/v1/telemetry/sources"


def make_message(source, payload, received_at):  # noqa: ANN001
    return TelemetryMessage.objects.create(
        source=source,
        topic=source.topic,
        payload=payload,
        received_at=received_at,
        status=TelemetryMessage.Status.ACCEPTED,
    )


def flat_readings(count=30, start=None, temperature=50.0):  # noqa: ANN001
    start = start or (timezone.now() - timedelta(hours=2))
    return [
        {
            "t": (start + timedelta(seconds=30 * index)).isoformat(),
            "v": {
                "temperatura": temperature + (index % 3) * 0.2,
                "vibracao": 2.0 + (index % 4) * 0.05,
            },
        }
        for index in range(count)
    ]


def create_source_with_messages(count=30, temperature=50.0):  # noqa: ANN001
    source = TelemetrySourceFactory()
    start = timezone.now() - timedelta(hours=2)
    for index in range(count):
        make_message(
            source,
            {"temperatura": temperature + (index % 3) * 0.2, "vibracao": 2.0},
            start + timedelta(seconds=30 * index),
        )
    return source


def create_detector(user, source, *, deployment="none", readings=None) -> AnomalyDetector:  # noqa: ANN001
    rows = readings or flat_readings()
    trained = services.train_detector(
        user=user,
        name="Detector de teste",
        asset=source.asset,
        source=source,
        origin="import",
        variables=["temperatura", "vibracao"],
        readings=rows,
        persistence=3,
        max_gap_minutes=30,
    )
    return services.deploy_detector(trained, deployment=deployment)


# ------------------------------------------------------------------ Etapa 1
def test_dataset_e_variaveis_aninhadas_do_envelope(auth_client, admin):
    source = TelemetrySourceFactory()
    base = timezone.now() - timedelta(minutes=10)
    for index in range(3):
        make_message(
            source,
            {
                "sensorId": "0cdf",
                "data": [
                    {
                        "timestamp": (base + timedelta(minutes=index)).isoformat(),
                        "data": {
                            "surfaceTemperature": 49.2 + index,
                            "velX": 1.77,
                            "status": True,
                        },
                    },
                    {
                        "timestamp": (base + timedelta(minutes=index, seconds=30)).isoformat(),
                        "data": {"surfaceTemperature": 50.0 + index, "velX": 2.0},
                    },
                ],
            },
            base + timedelta(minutes=index),
        )

    response = auth_client(admin).get(f"{ML}/sources/{source.id}/dataset/")
    assert response.status_code == 200
    body = response.json()
    assert body["count"] == 6
    variables = {item["name"]: item for item in body["variables"]}
    nested = variables["data[].data.surfaceTemperature"]
    assert nested["label"] == "surfaceTemperature"
    assert nested["group"] == "data[ ] › data"
    assert nested["numeric"] is True
    assert "data[].data.status" not in variables  # booleano fica de fora do dataset
    assert all("data[].data.surfaceTemperature" in row["v"] for row in body["readings"])


def test_serie_aninhada_usa_timestamp_da_leitura(auth_client, admin):
    source = TelemetrySourceFactory()
    base = timezone.now() - timedelta(hours=1)
    for index in range(2):
        make_message(
            source,
            {
                "data": [
                    {
                        "timestamp": (base + timedelta(minutes=index)).isoformat(),
                        "data": {"surfaceTemperature": 60 + index},
                    }
                ]
            },
            base + timedelta(minutes=index, seconds=5),
        )

    response = auth_client(admin).get(
        f"{TEL}/{source.id}/series/", {"variable": "data[].data.surfaceTemperature"}
    )
    body = response.json()
    assert body["numeric"] is True
    assert body["group"] == "data[ ] › data"
    assert len(body["points"]) == 2
    first = body["points"][0]["timestamp"]
    assert first.startswith((base + timedelta(minutes=0)).isoformat()[:16])


def test_payload_sem_lista_permanece_uma_leitura_por_mensagem(auth_client, admin):
    source = create_source_with_messages(count=5)
    body = auth_client(admin).get(f"{ML}/sources/{source.id}/dataset/").json()
    assert body["count"] == 5
    assert any(item["name"] == "temperatura" for item in body["variables"])


def test_importacao_de_json_nao_persiste(auth_client, analyst):
    payload = {
        "sensorId": "x",
        "data": [
            {"timestamp": "2026-12-01T10:00:00Z", "data": {"surfaceTemperature": 50, "velX": 1}},
            {"timestamp": "2026-12-01T10:01:00Z", "data": {"surfaceTemperature": 51, "velX": 2}},
        ],
    }
    upload = SimpleUploadedFile(
        "dados.json", json.dumps(payload).encode(), content_type="application/json"
    )
    response = auth_client(analyst).post(
        f"{ML}/dataset/import/", {"file": upload}, format="multipart"
    )
    assert response.status_code == 200
    body = response.json()
    assert body["count"] == 2
    assert any(item["name"] == "data[].data.velX" for item in body["variables"])
    assert TelemetryMessage.objects.count() == 0


def test_importacao_aceita_corpo_json(auth_client, admin):
    payload = {
        "data": [
            {"timestamp": "2026-12-01T10:00:00Z", "data": {"velX": 1.0}},
            {"timestamp": "2026-12-01T10:01:00Z", "data": {"velX": 2.0}},
        ]
    }
    response = auth_client(admin).post(f"{ML}/dataset/import/", payload, format="json")
    assert response.status_code == 200
    assert response.json()["count"] == 2


def test_importacao_rejeita_json_invalido_e_formato_desconhecido(auth_client, admin):
    client = auth_client(admin)
    invalid = SimpleUploadedFile("x.json", b"{nao-e-json", content_type="application/json")
    response = client.post(f"{ML}/dataset/import/", {"file": invalid}, format="multipart")
    assert response.status_code == 400

    unknown = SimpleUploadedFile("x.json", b'"apenas texto"', content_type="application/json")
    response = client.post(f"{ML}/dataset/import/", {"file": unknown}, format="multipart")
    assert response.status_code == 400


# ------------------------------------------------------------------- treino
def test_treino_pela_api_e_permissao(auth_client, admin, analyst, operator, db):
    source = create_source_with_messages()
    payload = {
        "name": "Detector compressor",
        "asset": str(source.asset_id),
        "source": str(source.id),
        "origin": "history",
        "variables": ["temperatura", "vibracao"],
        "failures_marked": [],
        "persistence": 3,
        "max_gap_minutes": 30,
    }
    forbidden = auth_client(operator).post(f"{ML}/models/", payload, format="json")
    assert forbidden.status_code == 403

    response = auth_client(analyst).post(f"{ML}/models/", payload, format="json")
    assert response.status_code == 201
    body = response.json()
    assert body["name"] == "Detector compressor"
    assert body["metrics"]["readings"] >= 20
    assert body["metrics"]["threshold"] > 0
    assert body["runtime"]["evaluated"] == 0
    assert body["deployment"] == "none"

    listing = auth_client(admin).get(f"{ML}/models/", {"asset": str(source.asset_id)})
    assert listing.json()["count"] == 1


def test_treino_com_leituras_importadas_e_falhas(auth_client, admin):
    asset = AssetFactory()
    readings = flat_readings(count=30)
    failures = [readings[-1]["t"]]
    response = auth_client(admin).post(
        f"{ML}/models/",
        {
            "name": "Importado",
            "asset": str(asset.id),
            "origin": "import",
            "variables": ["temperatura"],
            "failures_marked": failures,
            "readings": readings,
            "persistence": 2,
        },
        format="json",
    )
    assert response.status_code == 201, response.content
    body = response.json()
    assert body["origin"] == "import"
    assert body["failures_marked"] == failures
    assert body["persistence"] == 2


def test_treino_com_poucas_leituras_retorna_400(auth_client, admin):
    asset = AssetFactory()
    response = auth_client(admin).post(
        f"{ML}/models/",
        {
            "name": "Curto",
            "asset": str(asset.id),
            "origin": "import",
            "variables": ["temperatura"],
            "readings": flat_readings(count=5),
        },
        format="json",
    )
    assert response.status_code == 400
    assert "20" in str(response.json())


# ------------------------------------------------------------------ deployment
def test_deploy_background_edge_e_validacoes(auth_client, admin, analyst):
    source = create_source_with_messages()
    detector = create_detector(admin, source)
    client = auth_client(analyst)

    background = client.post(
        f"{ML}/models/{detector.id}/deploy/",
        {"deployment": "background", "persistence": 4, "max_gap_minutes": 15},
        format="json",
    )
    assert background.status_code == 200
    assert background.json()["deployment"] == "background"
    assert background.json()["persistence"] == 4

    invalid = client.post(
        f"{ML}/models/{detector.id}/deploy/", {"deployment": "edge"}, format="json"
    )
    assert invalid.status_code == 400

    edge = client.post(
        f"{ML}/models/{detector.id}/deploy/",
        {
            "deployment": "edge",
            "edge": {"broker_url": "127.0.0.1:1883", "topic": "cmms/ativo/1"},
        },
        format="json",
    )
    assert edge.status_code == 200
    assert edge.json()["deployment"] == "edge"
    assert edge.json()["edge"]["broker_url"] == "mqtt://127.0.0.1:1883"


# --------------------------------------------------------------- background
def anomaly_payload(value=75.0):  # noqa: ANN001
    return {"temperatura": value, "vibracao": 6.0}


def test_background_abre_uma_ordem_e_anota_novo_episodio(
    admin, django_capture_on_commit_callbacks, auth_client
):
    source = create_source_with_messages()
    detector = create_detector(admin, source, deployment="background")
    base = timezone.now() - timedelta(minutes=10)

    with django_capture_on_commit_callbacks(execute=True):
        for index in range(3):
            ingest_message(
                source.topic,
                json.dumps(anomaly_payload()),
                received_at=base + timedelta(seconds=index),
            )

    orders = MaintenanceOrder.objects.filter(asset=source.asset)
    assert orders.count() == 1
    order = orders.first()
    assert order.priority == MaintenanceOrder.Priority.ALTA
    assert order.status == MaintenanceOrder.Status.SOLICITADA
    assert "Detector de teste" in order.description
    assert "3 leituras anômalas seguidas" in order.description
    assert order.created_by.is_service_account is True

    detector.refresh_from_db()
    assert detector.evaluated == 3
    assert detector.consecutive == 3
    assert detector.last_status == "anomalia"

    with django_capture_on_commit_callbacks(execute=True):
        # leitura normal zera a sequência para um novo episódio
        ingest_message(
            source.topic,
            json.dumps({"temperatura": 50.2, "vibracao": 2.0}),
            received_at=base + timedelta(seconds=30),
        )
        for index in range(3):
            ingest_message(
                source.topic,
                json.dumps(anomaly_payload()),
                received_at=base + timedelta(minutes=1, seconds=index),
            )

    assert MaintenanceOrder.objects.filter(asset=source.asset).count() == 1
    assert order.events.filter(event_type="note").exists()
    assert AnomalyEvent.objects.filter(detector=detector).count() == 2


def test_background_ignora_instante_repetido(admin, django_capture_on_commit_callbacks):
    source = create_source_with_messages()
    detector = create_detector(admin, source, deployment="background")
    moment = timezone.now() - timedelta(minutes=5)

    with django_capture_on_commit_callbacks(execute=True):
        ingest_message(source.topic, json.dumps(anomaly_payload()), received_at=moment)

    detector.refresh_from_db()
    evaluated = detector.evaluated
    with django_capture_on_commit_callbacks(execute=True):
        ingest_message(source.topic, json.dumps(anomaly_payload()), received_at=moment)

    detector.refresh_from_db()
    assert detector.evaluated == evaluated


# ---------------------------------------------------------------------- edge
def make_edge_key(detector):  # noqa: ANN001
    key, raw = ApiKey.generate(
        name="Edge test",
        service_user=services.service_user(),
        scopes=["ml:edge"],
    )
    detector.edge_api_key = key
    detector.save(update_fields=["edge_api_key"])
    return key, raw


def api_key_client(raw):  # noqa: ANN001
    from rest_framework.test import APIClient

    client = APIClient()
    client.credentials(HTTP_X_API_KEY=raw)
    return client


def test_edge_heartbeat_anomalia_e_idempotencia(admin):
    source = create_source_with_messages()
    detector = create_detector(admin, source)
    services.deploy_detector(
        detector,
        deployment="edge",
        edge={"broker_url": "ws://127.0.0.1:8080/mqtt", "topic": source.topic},
    )
    _, raw = make_edge_key(detector)
    client = api_key_client(raw)

    heartbeat = client.post(
        f"{ML}/edge/heartbeat/",
        {
            "connected": True,
            "broker_url": "ws://127.0.0.1:8080/mqtt",
            "topic": source.topic,
            "messages": 42,
            "hostname": "PC-OFICINA",
            "last_score": 0.4,
        },
        format="json",
    )
    assert heartbeat.status_code == 200
    detector.refresh_from_db()
    assert detector.edge_last_contact_at is not None
    assert detector.edge_status["hostname"] == "PC-OFICINA"
    assert detector.edge_status["messages"] == 42
    assert detector.last_score == pytest.approx(0.4)

    moment = timezone.now() - timedelta(minutes=1)
    body = {
        "reading_at": moment.isoformat(),
        "score": 9.5,
        "threshold": detector.threshold,
        "contributions": [{"variable": "temperatura", "z": 8.0, "value": 75.0}],
        "hostname": "PC-OFICINA",
        "consecutive": 3,
    }
    created = client.post(f"{ML}/edge/anomaly/", body, format="json")
    assert created.status_code == 201
    assert created.json()["order_created"] is True
    assert created.json()["order"]["number"] == 1

    duplicate = client.post(f"{ML}/edge/anomaly/", body, format="json")
    assert duplicate.status_code == 200
    assert duplicate.json()["duplicate"] is True
    assert MaintenanceOrder.objects.count() == 1


def test_edge_recusa_modelo_fora_do_modo_edge(admin):
    source = create_source_with_messages()
    detector = create_detector(admin, source, deployment="background")
    _, raw = make_edge_key(detector)

    response = api_key_client(raw).post(
        f"{ML}/edge/anomaly/",
        {"reading_at": timezone.now().isoformat(), "score": 9.0},
        format="json",
    )
    assert response.status_code == 409


def test_edge_rejeita_escopo_errado_e_chave_de_outro_modelo(admin):
    source = create_source_with_messages()
    detector = create_detector(admin, source)
    services.deploy_detector(
        detector, deployment="edge", edge={"broker_url": "mqtt://host:1883", "topic": "x/#"}
    )
    _, raw = make_edge_key(detector)

    other = ApiKey.generate(
        name="Sem escopo", service_user=services.service_user(), scopes=["telemetry:read"]
    )[1]
    assert (
        api_key_client(other)
        .post(f"{ML}/edge/heartbeat/", {"connected": True}, format="json")
        .status_code
        == 403
    )

    stranger, stranger_raw = ApiKey.generate(
        name="Outro modelo", service_user=services.service_user(), scopes=["ml:edge"]
    )
    response = api_key_client(stranger_raw).post(
        f"{ML}/edge/heartbeat/", {"connected": True}, format="json"
    )
    assert response.status_code == 403
    assert stranger.is_valid


def test_pacote_edge_gera_zip_com_config_e_rotaciona_chave(admin, auth_client, settings, tmp_path):
    source = create_source_with_messages()
    detector = create_detector(admin, source)
    services.deploy_detector(
        detector,
        deployment="edge",
        edge={"broker_url": "ws://127.0.0.1:8080/mqtt", "topic": source.topic},
    )

    dist = tmp_path / "edge-dist"
    dist.mkdir()
    (dist / "cmms-edge-windows-amd64.exe").write_bytes(b"MZ-fake")
    (dist / "cmms-edge-macos-universal").write_bytes(b"MAC-fake")
    settings.ML_EDGE_DIST_DIR = str(dist)

    client = auth_client(admin)
    response = client.post(
        f"{ML}/models/{detector.id}/edge-package/", {"system": "windows"}, format="json"
    )
    assert response.status_code == 200
    assert response["Content-Type"] == "application/zip"

    archive = zipfile.ZipFile(io.BytesIO(response.content))
    names = archive.namelist()
    assert "cmms-edge.exe" in names
    assert "config.json" in names
    assert "LEIA-ME.txt" in names
    config = json.loads(archive.read("config.json"))
    assert config["model_id"] == str(detector.id)
    assert config["broker_url"] == "ws://127.0.0.1:8080/mqtt"
    assert config["api_key"]
    assert config["model"]["threshold"] == pytest.approx(detector.threshold)
    assert archive.getinfo("cmms-edge.exe").external_attr >> 16 & 0o777 == 0o755

    detector.refresh_from_db()
    first_key = detector.edge_api_key
    second = client.post(
        f"{ML}/models/{detector.id}/edge-package/", {"system": "mac"}, format="json"
    )
    assert second.status_code == 200
    detector.refresh_from_db()
    first_key.refresh_from_db()
    assert first_key.is_revoked is True
    assert detector.edge_api_key_id != first_key.id

    mac_archive = zipfile.ZipFile(io.BytesIO(second.content))
    assert "cmms-edge" in mac_archive.namelist()


@override_settings(ML_EDGE_DIST_DIR="/inexistente")
def test_pacote_edge_sem_binario_retorna_400(admin, auth_client):
    source = create_source_with_messages()
    detector = create_detector(admin, source)
    services.deploy_detector(
        detector, deployment="edge", edge={"broker_url": "mqtt://host:1883", "topic": "x"}
    )
    response = auth_client(admin).post(
        f"{ML}/models/{detector.id}/edge-package/", {"system": "windows"}, format="json"
    )
    assert response.status_code == 400
    assert "indisponível" in str(response.json())


def test_eventos_da_api_incluem_ordem(admin, auth_client):
    source = create_source_with_messages()
    detector = create_detector(admin, source, deployment="background")
    services.record_anomaly(
        detector,
        reading_at=timezone.now(),
        score=9.0,
        threshold=detector.threshold,
        contributions=[],
        origin="background",
    )
    response = auth_client(admin).get(f"{ML}/models/{detector.id}/events/")
    body = response.json()
    assert body["count"] == 1
    assert body["results"][0]["order"]["number"] == 1
    assert body["results"][0]["order_created"] is True
