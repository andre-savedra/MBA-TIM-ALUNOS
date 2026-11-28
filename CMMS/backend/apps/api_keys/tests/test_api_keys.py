"""Testes de chaves de API."""

from __future__ import annotations

import logging

import pytest
from django.utils import timezone
from rest_framework.test import APIClient

from apps.accounts.models import Role
from apps.api_keys.models import ApiKey, ApiKeyEvent

pytestmark = pytest.mark.django_db


def issue_key(client, service_user, scopes=None, name="Integração", **extra):
    payload = {
        "name": name,
        "service_user": service_user.id,
        "scopes": scopes or ["inventory:read", "orders:read", "orders:write"],
    }
    payload.update(extra)
    response = client.post("/api/v1/api-keys/", payload)
    assert response.status_code == 201, response.data
    return response.data


def test_only_admin_can_issue_keys(operator_client, analyst_client, operator_user):
    payload = {"name": "x", "service_user": operator_user.id, "scopes": ["inventory:read"]}
    assert operator_client.post("/api/v1/api-keys/", payload).status_code == 403
    assert analyst_client.post("/api/v1/api-keys/", payload).status_code == 403


def test_value_is_returned_once_and_never_stored_in_plain_text(admin_client, make_user):
    service_user = make_user(role=Role.ANALISTA, email="servico@cmms.test")
    data = issue_key(admin_client, service_user)
    raw = data["key"]

    assert raw.startswith(data["prefix"])
    assert "warning" in data

    stored = ApiKey.objects.get(pk=data["id"])
    assert stored.key_hash != raw
    assert raw not in str(stored.__dict__)

    listing = admin_client.get("/api/v1/api-keys/")
    assert listing.status_code == 200
    assert raw not in str(listing.data)
    assert data["prefix"] in str(listing.data)


def test_invalid_scope_is_rejected(admin_client, make_user):
    service_user = make_user(role=Role.ANALISTA, email="escopo@cmms.test")
    response = admin_client.post(
        "/api/v1/api-keys/",
        {"name": "x", "service_user": service_user.id, "scopes": ["voar"]},
    )
    assert response.status_code == 400
    assert "inválidos" in str(response.data).lower() or "invalid" in str(response.data).lower()


def test_valid_key_authenticates(admin_client, make_user, plant):
    service_user = make_user(role=Role.ANALISTA, email="api@cmms.test")
    data = issue_key(admin_client, service_user)

    client = APIClient()
    client.credentials(HTTP_X_API_KEY=data["key"])
    response = client.get("/api/v1/inventory/assets/")
    assert response.status_code == 200
    assert any(item["code"] == "AT-001" for item in response.data["results"])


def test_invalid_and_malformed_keys_are_rejected(admin_client):
    client = APIClient()
    client.credentials(HTTP_X_API_KEY="chave-inexistente")
    assert client.get("/api/v1/inventory/assets/").status_code == 401

    client.credentials(HTTP_X_API_KEY="ck_deadbeef.semhash")
    assert client.get("/api/v1/inventory/assets/").status_code == 401


def test_revoked_key_stops_working_immediately(admin_client, make_user):
    service_user = make_user(role=Role.ANALISTA, email="revogar@cmms.test")
    data = issue_key(admin_client, service_user)

    client = APIClient()
    client.credentials(HTTP_X_API_KEY=data["key"])
    assert client.get("/api/v1/inventory/assets/").status_code == 200

    assert admin_client.post(f"/api/v1/api-keys/{data['id']}/revoke/").status_code == 200
    assert client.get("/api/v1/inventory/assets/").status_code == 401


def test_expired_key_is_rejected(admin_client, make_user):
    service_user = make_user(role=Role.ANALISTA, email="expirada@cmms.test")
    data = issue_key(admin_client, service_user)
    ApiKey.objects.filter(pk=data["id"]).update(
        expires_at=timezone.now() - timezone.timedelta(minutes=1)
    )

    client = APIClient()
    client.credentials(HTTP_X_API_KEY=data["key"])
    assert client.get("/api/v1/inventory/assets/").status_code == 401


def test_insufficient_scope_returns_403(admin_client, make_user, plant):
    service_user = make_user(role=Role.ANALISTA, email="escopo2@cmms.test")
    data = issue_key(admin_client, service_user, scopes=["orders:read"])

    client = APIClient()
    client.credentials(HTTP_X_API_KEY=data["key"])
    response = client.post(
        "/api/v1/orders/",
        {
            "asset": str(plant["asset"].id),
            "title": "Sem escopo",
            "description": "Teste de escopo",
            "priority": "baixa",
        },
    )
    assert response.status_code == 403
    assert "escopo" in str(response.data).lower()


def test_last_used_is_updated(admin_client, make_user):
    service_user = make_user(role=Role.ANALISTA, email="uso@cmms.test")
    data = issue_key(admin_client, service_user)

    client = APIClient()
    client.credentials(HTTP_X_API_KEY=data["key"])
    client.get("/api/v1/inventory/assets/")

    stored = ApiKey.objects.get(pk=data["id"])
    assert stored.last_used_at is not None


def test_audit_events_are_created(admin_client, make_user):
    service_user = make_user(role=Role.ANALISTA, email="auditoria@cmms.test")
    data = issue_key(admin_client, service_user)
    admin_client.post(f"/api/v1/api-keys/{data['id']}/revoke/")

    actions = list(ApiKeyEvent.objects.filter(api_key_id=data["id"]).values_list("action", flat=True))
    assert "created" in actions
    assert "revoked" in actions

    events = admin_client.get(f"/api/v1/api-keys/{data['id']}/events/")
    assert events.status_code == 200
    assert len(events.data) >= 2


def test_key_value_is_not_written_to_logs(admin_client, make_user, caplog, plant):
    service_user = make_user(role=Role.ANALISTA, email="log@cmms.test")
    data = issue_key(admin_client, service_user)

    client = APIClient()
    client.credentials(HTTP_X_API_KEY=data["key"])
    with caplog.at_level(logging.DEBUG):
        client.get("/api/v1/inventory/assets/")

    assert data["key"] not in caplog.text
