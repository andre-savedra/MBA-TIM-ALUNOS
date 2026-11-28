"""Testes da telemetria: ingestão, JSON bruto, histórico e séries."""

from __future__ import annotations

from datetime import timedelta

import pytest
from django.utils import timezone

from apps.telemetry.models import TelemetryMessage, TelemetrySource
from apps.telemetry.services import (
    backoff_delay,
    build_series,
    flatten_payload,
    numeric_variables,
    store_message,
)

pytestmark = pytest.mark.django_db


def make_source(asset, topic="cmms/linha-a/ativo-a", **extra):
    return TelemetrySource.objects.create(asset=asset, topic=topic, variables=["temp"], **extra)


def test_flatten_payload_handles_nested_and_lists():
    payload = {"temp": 23.5, "motor": {"rpm": 1500, "status": "ok"}, "sensores": [{"v": 1}, {"v": 2}]}
    flat = flatten_payload(payload)
    assert flat["temp"] == 23.5
    assert flat["motor.rpm"] == 1500
    assert flat["motor.status"] == "ok"
    assert flat["sensores.0.v"] == 1
    assert flat["sensores.1.v"] == 2


def test_numeric_variables_ignore_booleans_and_text():
    payload = {"a": 1, "b": "texto", "c": True, "d": 2.5, "e": {"f": 3}}
    numbers = numeric_variables(payload)
    assert numbers == {"a": 1.0, "d": 2.5, "e.f": 3.0}


def test_store_message_links_source_and_updates_last_seen(plant):
    source = make_source(plant["asset"])
    message = store_message(topic=source.topic, raw='{"temp": 21.5, "extra": "preservado"}')

    assert message.status == "accepted"
    assert message.source_id == source.id
    assert message.payload["extra"] == "preservado"
    source.refresh_from_db()
    assert source.last_message_at is not None


def test_invalid_payload_is_stored_as_rejected_and_does_not_stop_ingestion(plant):
    source = make_source(plant["asset"])
    rejected = store_message(topic=source.topic, raw="nao é json")
    assert rejected.status == "rejected"
    assert rejected.payload is None
    assert "JSON" in rejected.error

    accepted = store_message(topic=source.topic, raw='{"temp": 20}')
    assert accepted.status == "accepted"
    assert TelemetryMessage.objects.count() == 2


def test_unknown_topic_is_stored_as_unlinked(plant):
    message = store_message(topic="cmms/desconhecido", raw='{"temp": 1}')
    assert message.status == "unlinked"
    assert message.source is None
    assert message.payload == {"temp": 1}


def test_backoff_is_exponential_and_capped():
    assert backoff_delay(0) == 1.0
    assert backoff_delay(1) == 2.0
    assert backoff_delay(2) == 4.0
    assert backoff_delay(20) == 60.0


def test_offline_status_by_last_message(plant):
    source = make_source(plant["asset"], offline_after_seconds=60)
    assert source.is_offline is True
    assert source.communication_status == "sem_comunicacao"

    source.last_message_at = timezone.now()
    source.save(update_fields=["last_message_at"])
    assert source.is_offline is False
    assert source.communication_status == "conectado"

    source.last_message_at = timezone.now() - timedelta(minutes=10)
    source.save(update_fields=["last_message_at"])
    assert source.is_offline is True


def test_source_endpoints_filter_connected_and_disconnected(analyst_client, plant):
    online = make_source(plant["asset"])
    online.last_message_at = timezone.now()
    online.save(update_fields=["last_message_at"])

    offline_asset = plant["asset"].__class__.objects.create(
        line=plant["line"], name="Ativo B", code="AT-002"
    )
    make_source(offline_asset, topic="cmms/linha-a/ativo-b")

    connected = analyst_client.get("/api/v1/telemetry/sources/?communication=online")
    assert connected.data["count"] == 1
    assert connected.data["results"][0]["communication_status"] == "conectado"

    disconnected = analyst_client.get("/api/v1/telemetry/sources/?communication=offline")
    assert disconnected.data["count"] == 1
    assert disconnected.data["results"][0]["asset_code"] == "AT-002"


def test_latest_returns_payload_and_server_time(analyst_client, plant):
    source = make_source(plant["asset"])
    store_message(topic=source.topic, raw='{"temp": 30}')
    store_message(topic=source.topic, raw='{"temp": 31}')

    response = analyst_client.get(f"/api/v1/telemetry/sources/{source.id}/latest/")
    assert response.status_code == 200
    assert response.data["latest_payload"] == {"temp": 31}
    assert len(response.data["messages"]) == 2
    assert "server_time" in response.data

    since = response.data["messages"][0]["received_at"]
    filtered = analyst_client.get(f"/api/v1/telemetry/sources/{source.id}/latest/?since={since}")
    assert filtered.status_code == 200


def test_messages_validate_interval_and_return_history(analyst_client, plant):
    source = make_source(plant["asset"])
    store_message(topic=source.topic, raw='{"temp": 1}')
    store_message(topic=source.topic, raw='{"temp": 2}')

    response = analyst_client.get(f"/api/v1/telemetry/sources/{source.id}/messages/")
    assert response.status_code == 200
    assert response.data["count"] == 2

    invalid = analyst_client.get(
        f"/api/v1/telemetry/sources/{source.id}/messages/?start=2026-01-02&end=2026-01-01"
    )
    assert invalid.status_code == 400

    empty = analyst_client.get(
        f"/api/v1/telemetry/sources/{source.id}/messages/?start=2000-01-01&end=2000-01-02"
    )
    assert empty.status_code == 200
    assert empty.data["count"] == 0


def test_history_preserves_original_json(analyst_client, plant):
    source = make_source(plant["asset"])
    store_message(topic=source.topic, raw='{"motor": {"rpm": 1500}, "novo_campo": true}')

    response = analyst_client.get(f"/api/v1/telemetry/sources/{source.id}/messages/")
    item = response.data["results"][0]
    assert item["payload"]["motor"]["rpm"] == 1500
    assert item["payload"]["novo_campo"] is True
    assert item["flat"]["motor.rpm"] == 1500


def test_series_keeps_gaps_for_missing_variable(plant):
    source = make_source(plant["asset"])
    now = timezone.now()
    store_message(topic=source.topic, raw='{"temp": 20}', received_at=now - timedelta(minutes=3))
    store_message(topic=source.topic, raw='{"hum": 50}', received_at=now - timedelta(minutes=2))
    store_message(topic=source.topic, raw='{"temp": 22}', received_at=now - timedelta(minutes=1))

    series = build_series(source, "temp", now - timedelta(minutes=10), now)
    assert len(series["points"]) == 3
    assert series["points"][0]["value"] == 20.0
    assert series["points"][1]["value"] is None
    assert series["points"][2]["value"] == 22.0
    assert series["numeric_variables"] == ["hum", "temp"]


def test_series_endpoint_rejects_textual_variable(analyst_client, plant):
    source = make_source(plant["asset"])
    store_message(topic=source.topic, raw='{"estado": "ligado"}')

    response = analyst_client.get(f"/api/v1/telemetry/sources/{source.id}/series/?variable=estado")
    assert response.status_code == 400

    missing = analyst_client.get(f"/api/v1/telemetry/sources/{source.id}/series/")
    assert missing.status_code == 400


def test_series_endpoint_returns_points(analyst_client, plant):
    source = make_source(plant["asset"])
    store_message(topic=source.topic, raw='{"temp": 25}')
    response = analyst_client.get(f"/api/v1/telemetry/sources/{source.id}/series/?variable=temp")
    assert response.status_code == 200
    assert response.data["variable"] == "temp"
    assert len(response.data["points"]) == 1


def test_operator_cannot_manage_telemetry_sources(operator_client, plant):
    response = operator_client.post(
        "/api/v1/telemetry/sources/",
        {"asset": str(plant["asset"].id), "topic": "cmms/linha-a/ativo-a", "variables": ["temp"]},
    )
    assert response.status_code == 403


def test_analyst_creates_source(analyst_client, plant):
    response = analyst_client.post(
        "/api/v1/telemetry/sources/",
        {
            "asset": str(plant["asset"].id),
            "topic": "cmms/linha-a/ativo-a",
            "variables": ["temp", "vibracao"],
            "offline_after_seconds": 120,
        },
    )
    assert response.status_code == 201, response.data
    assert response.data["communication_status"] == "sem_comunicacao"


def test_export_json_contains_filtered_messages(analyst_client, plant):
    import json as jsonlib

    source = make_source(plant["asset"])
    store_message(topic=source.topic, raw='{"temp": 20, "motor": {"rpm": 1500}}')
    store_message(topic=source.topic, raw='{"temp": 21}')

    response = analyst_client.get(f"/api/v1/telemetry/sources/{source.id}/export/")
    assert response.status_code == 200
    assert response["Content-Type"].startswith("application/json")
    assert "attachment" in response["Content-Disposition"]
    assert "telemetria-AT-001" in response["Content-Disposition"]

    payload = jsonlib.loads(response.content)
    assert payload["count"] == 2
    assert payload["source"]["asset"] == "AT-001"
    assert payload["messages"][0]["payload"]["motor"]["rpm"] == 1500
    assert payload["truncated"] is False


def test_export_json_respects_period(analyst_client, plant):
    import json as jsonlib

    source = make_source(plant["asset"])
    store_message(
        topic=source.topic,
        raw='{"temp": 10}',
        received_at=timezone.now() - timedelta(days=30),
    )

    recent = analyst_client.get(
        f"/api/v1/telemetry/sources/{source.id}/export/",
        {"start": timezone.now().isoformat()},
    )
    assert jsonlib.loads(recent.content)["count"] == 0

    everything = analyst_client.get(f"/api/v1/telemetry/sources/{source.id}/export/")
    assert jsonlib.loads(everything.content)["count"] == 1


def test_export_json_requires_authentication(api_client, plant):
    source = make_source(plant["asset"])
    assert api_client.get(f"/api/v1/telemetry/sources/{source.id}/export/").status_code == 401
