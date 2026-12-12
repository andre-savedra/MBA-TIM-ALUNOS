from __future__ import annotations

from datetime import timedelta

import pytest
from django.core.management import call_command
from django.utils import timezone

from apps.telemetry.models import TelemetryMessage
from apps.telemetry.services import (
    flatten_payload,
    ingest_message,
    ingest_messages,
    is_number,
    mqtt_topic_matches,
)
from tests.factories import AssetFactory, TelemetrySourceFactory

pytestmark = pytest.mark.django_db
BASE = "/api/v1/telemetry/sources/"


def test_flatten_payload_aninhado_e_tipos_mistos():
    payload = {
        "temperatura": 72.5,
        "motor": {"rpm": 1800, "estado": "ligado"},
        "sensores": [{"id": 1}, {"id": 2}],
        "ativo": True,
        "nulo": None,
    }
    flat = flatten_payload(payload)
    assert flat["temperatura"] == 72.5
    assert flat["motor.rpm"] == 1800
    assert flat["motor.estado"] == "ligado"
    assert flat["sensores"] == [{"id": 1}, {"id": 2}]
    assert flat["ativo"] is True
    assert is_number(flat["motor.rpm"]) is True
    assert is_number(True) is False


def test_ingestao_preserva_campos_extras_e_bruto():
    source = TelemetrySourceFactory(topic="cmms/ativo/1")
    raw = '{"temperatura": 70, "extra": {"campo_novo": [1, 2, 3]}}'
    message = ingest_message("cmms/ativo/1", raw)
    message.refresh_from_db()
    assert message.status == TelemetryMessage.Status.ACCEPTED
    assert message.source_id == source.id
    assert message.payload["extra"]["campo_novo"] == [1, 2, 3]
    assert message.raw_payload == raw


def test_payload_invalido_registrado_como_rejeitado():
    TelemetrySourceFactory(topic="cmms/ativo/2")
    message = ingest_message("cmms/ativo/2", b"{nao-e-json")
    assert message.status == TelemetryMessage.Status.REJECTED
    assert message.payload is None
    assert message.raw_payload == "{nao-e-json"
    assert message.error


def test_topico_desconhecido_fica_nao_vinculado():
    message = ingest_message("topico/orfao", b'{"x": 1}')
    assert message.status == TelemetryMessage.Status.UNLINKED
    assert message.source is None
    assert message.payload == {"x": 1}


def test_ingestao_continua_apos_erro():
    TelemetrySourceFactory(topic="cmms/ativo/3")
    results = ingest_messages(
        [
            ("cmms/ativo/3", b'{"valor": 1}'),
            ("cmms/ativo/3", b"invalido"),
            ("cmms/ativo/3", b'{"valor": 2}'),
        ]
    )
    assert results == {"accepted": 2, "rejected": 1, "unlinked": 0}


def test_curingas_mqtt():
    assert mqtt_topic_matches("cmms/+/temperatura", "cmms/ativo1/temperatura")
    assert mqtt_topic_matches("cmms/#", "cmms/ativo1/temperatura")
    assert not mqtt_topic_matches("cmms/+/temperatura", "cmms/ativo1/vibracao")


def test_resolucao_por_curinga():
    source = TelemetrySourceFactory(topic="fabrica/+/dados")
    message = ingest_message("fabrica/linha1/dados", b'{"ok": true}')
    assert message.status == TelemetryMessage.Status.ACCEPTED
    assert message.source_id == source.id


def test_sem_comunicacao_recente():
    source = TelemetrySourceFactory(inactivity_limit_minutes=10)
    old = timezone.now() - timedelta(minutes=30)
    TelemetryMessage.objects.create(
        source=source,
        topic=source.topic,
        received_at=old,
        payload={"x": 1},
        status=TelemetryMessage.Status.ACCEPTED,
    )
    assert source.is_connected() is False
    assert source.is_connected(last_message_at=timezone.now()) is True


def test_listagem_agrupada_conectados_e_sem_conexao(auth_client, admin):
    connected = TelemetrySourceFactory()
    stale = TelemetrySourceFactory()
    TelemetryMessage.objects.create(
        source=connected,
        topic=connected.topic,
        payload={"x": 1},
        status=TelemetryMessage.Status.ACCEPTED,
    )
    TelemetryMessage.objects.create(
        source=stale,
        topic=stale.topic,
        received_at=timezone.now() - timedelta(hours=4),
        payload={"x": 1},
        status=TelemetryMessage.Status.ACCEPTED,
    )
    without = AssetFactory()
    response = auth_client(admin).get(f"{BASE}?grouped=true")
    assert response.status_code == 200
    body = response.json()
    assert body["counts"]["connected"] == 1
    assert body["counts"]["disconnected"] == 1
    assert len(body["assets_without_source"]) >= 1
    assert any(str(item["id"]) == str(without.id) for item in body["assets_without_source"])


def test_listagem_paginada_inclui_status(auth_client, admin):
    TelemetrySourceFactory()
    response = auth_client(admin).get(BASE)
    assert response.status_code == 200
    body = response.json()
    assert body["count"] == 1
    assert body["results"][0]["connected"] is False


def test_latest_com_since(auth_client, admin):
    source = TelemetrySourceFactory()
    first = TelemetryMessage.objects.create(
        source=source,
        topic=source.topic,
        payload={"temperatura": 60},
        status=TelemetryMessage.Status.ACCEPTED,
    )
    second = TelemetryMessage.objects.create(
        source=source,
        topic=source.topic,
        payload={"temperatura": 61},
        status=TelemetryMessage.Status.ACCEPTED,
    )
    client = auth_client(admin)
    response = client.get(f"{BASE}{source.id}/latest/")
    body = response.json()
    assert body["count"] == 2
    assert body["has_recent_data"] is True
    assert body["latest_payload"]["temperatura"] == 61
    since = client.get(
        f"{BASE}{source.id}/latest/", {"since": first.received_at.isoformat()}
    ).json()
    assert since["count"] == 1
    assert since["latest_payload"]["temperatura"] == 61
    assert second.received_at >= first.received_at


def test_latest_sem_dados_recentes(auth_client, admin):
    source = TelemetrySourceFactory()
    response = auth_client(admin).get(f"{BASE}{source.id}/latest/")
    body = response.json()
    assert body["count"] == 0
    assert body["has_recent_data"] is False
    assert body["latest_payload"] is None


def test_historico_com_filtro_de_datas_e_intervalo_invalido(auth_client, admin):
    source = TelemetrySourceFactory()
    for hour in range(3):
        TelemetryMessage.objects.create(
            source=source,
            topic=source.topic,
            received_at=timezone.now().replace(hour=hour, minute=0, second=0, microsecond=0),
            payload={"x": hour},
            status=TelemetryMessage.Status.ACCEPTED,
        )
    client = auth_client(admin)
    response = client.get(f"{BASE}{source.id}/messages/")
    body = response.json()
    assert body["count"] == 3
    assert body["page"] == 1
    assert len(body["results"]) == 3
    assert body["results"][0]["payload"]["x"] == 2

    invalid = client.get(
        f"{BASE}{source.id}/messages/",
        {"start": "2026-02-02", "end": "2026-01-01"},
    )
    assert invalid.status_code == 400
    assert "posterior" in invalid.json()["detail"].lower()

    empty = client.get(
        f"{BASE}{source.id}/messages/",
        {"start": "2020-01-01", "end": "2020-01-02"},
    ).json()
    assert empty["count"] == 0
    assert empty["empty"] is True


def test_series_numerica_com_lacunas_e_textual(auth_client, admin):
    source = TelemetrySourceFactory()
    now = timezone.now()
    TelemetryMessage.objects.create(
        source=source,
        topic=source.topic,
        received_at=now - timedelta(minutes=3),
        payload={"motor": {"temperatura": 70}},
        status=TelemetryMessage.Status.ACCEPTED,
    )
    TelemetryMessage.objects.create(
        source=source,
        topic=source.topic,
        received_at=now - timedelta(minutes=2),
        payload={"outro": 1},
        status=TelemetryMessage.Status.ACCEPTED,
    )
    TelemetryMessage.objects.create(
        source=source,
        topic=source.topic,
        received_at=now - timedelta(minutes=1),
        payload={"motor": {"temperatura": 72}},
        status=TelemetryMessage.Status.ACCEPTED,
    )
    client = auth_client(admin)
    response = client.get(f"{BASE}{source.id}/series/", {"variable": "motor.temperatura"})
    body = response.json()
    assert body["numeric"] is True
    assert [point["value"] for point in body["points"]] == [70, None, 72]
    assert body["gaps"] == 1

    textual = TelemetryMessage.objects.create(
        source=source,
        topic=source.topic,
        received_at=now,
        payload={"estado": "ligado"},
        status=TelemetryMessage.Status.ACCEPTED,
    )
    response = client.get(f"{BASE}{source.id}/series/", {"variable": "estado"})
    body = response.json()
    assert body["numeric"] is False
    assert body["points"] == []
    assert "não é numérica" in body["message"]

    missing = client.get(f"{BASE}{source.id}/series/", {"variable": "inexistente"}).json()
    assert missing["numeric"] is False

    no_variable = client.get(f"{BASE}{source.id}/series/")
    assert no_variable.status_code == 400
    assert textual.payload == {"estado": "ligado"}


def test_variaveis_disponiveis(auth_client, admin):
    source = TelemetrySourceFactory()
    TelemetryMessage.objects.create(
        source=source,
        topic=source.topic,
        payload={"temperatura": 70, "estado": "ligado", "motor": {"rpm": 1500}},
        status=TelemetryMessage.Status.ACCEPTED,
    )
    body = auth_client(admin).get(f"{BASE}{source.id}/variables/").json()
    by_name = {item["name"]: item for item in body["variables"]}
    assert by_name["temperatura"]["numeric"] is True
    assert by_name["estado"]["numeric"] is False
    assert by_name["motor.rpm"]["numeric"] is True


def test_crud_fonte_e_permissao(auth_client, admin, operator, analyst):
    asset = AssetFactory()
    payload = {
        "asset": str(asset.id),
        "topic": "planta/linha1/ativo1",
        "expected_variables": ["temperatura", "vibracao"],
        "inactivity_limit_minutes": 15,
    }
    forbidden = auth_client(operator).post(BASE, payload, format="json")
    assert forbidden.status_code == 403
    created = auth_client(analyst).post(BASE, payload, format="json")
    assert created.status_code == 201
    source_id = created.json()["id"]
    duplicate = auth_client(admin).post(BASE, payload, format="json")
    assert duplicate.status_code == 400
    detail = auth_client(admin).get(f"{BASE}{source_id}/")
    assert detail.json()["topic"] == "planta/linha1/ativo1"


def test_comando_ingest_self_test(capsys):
    call_command("ingest_mqtt", "--self-test")
    output = capsys.readouterr().out
    assert "Configuração válida" in output


def test_api_telemetria_exige_autenticacao(api_client):
    assert api_client.get(BASE).status_code == 401
