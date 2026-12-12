from __future__ import annotations

import logging
from datetime import timedelta

import pytest
from django.utils import timezone

from apps.api_keys.models import ApiKey, ApiKeyAuditLog, hash_key

pytestmark = pytest.mark.django_db

BASE = "/api/v1/api-keys/"


def create_key(client, service_user, scopes=None, name="Integração ERP"):
    response = client.post(
        BASE,
        {
            "name": name,
            "service_user": str(service_user.id),
            "scopes": scopes or ["orders:read", "inventory:read"],
        },
        format="json",
    )
    assert response.status_code == 201, response.content
    return response.json()


def test_chave_armazena_apenas_hash(auth_client, admin, operator):
    data = create_key(auth_client(admin), operator)
    raw = data["key"]
    key = ApiKey.objects.get(pk=data["id"])
    assert key.key_hash == hash_key(raw)
    assert key.key_hash != raw
    assert raw not in str(key.__dict__)
    assert data["prefix"] == raw[:8]
    assert data["masked_key"].startswith(data["prefix"])
    assert raw not in data["masked_key"]


def test_listagem_nao_devolve_valor(auth_client, admin, operator):
    create_key(auth_client(admin), operator)
    response = auth_client(admin).get(BASE)
    assert response.status_code == 200
    body = response.json()
    assert body["count"] == 1
    item = body["results"][0]
    assert "key" not in item
    assert item["masked_key"]
    assert len(item["masked_key"]) < 30


def test_autenticacao_por_chave_e_ultimo_uso(auth_client, admin, operator):
    data = create_key(auth_client(admin), operator)
    from rest_framework.test import APIClient

    client = APIClient()
    client.credentials(HTTP_X_API_KEY=data["key"])
    response = client.get("/api/v1/inventory/plant-units/")
    assert response.status_code == 200
    key = ApiKey.objects.get(pk=data["id"])
    assert key.last_used_at is not None


def test_chave_invalida_revogada_e_expirada(auth_client, admin, operator):
    from rest_framework.test import APIClient

    data = create_key(auth_client(admin), operator)
    key = ApiKey.objects.get(pk=data["id"])
    client = APIClient()
    client.credentials(HTTP_X_API_KEY="valor-que-nao-existe")
    assert client.get("/api/v1/inventory/plant-units/").status_code == 401

    key.revoked_at = timezone.now()
    key.save(update_fields=["revoked_at"])
    client.credentials(HTTP_X_API_KEY=data["key"])
    assert client.get("/api/v1/inventory/plant-units/").status_code == 401

    key.revoked_at = None
    key.expires_at = timezone.now() - timedelta(minutes=1)
    key.save(update_fields=["revoked_at", "expires_at"])
    assert client.get("/api/v1/inventory/plant-units/").status_code == 401


def test_escopo_insuficiente_responde_403(auth_client, admin, operator):
    from rest_framework.test import APIClient

    data = create_key(auth_client(admin), operator, scopes=["inventory:read"])
    client = APIClient()
    client.credentials(HTTP_X_API_KEY=data["key"])
    assert client.get("/api/v1/orders/").status_code == 403


def test_escopo_invalido_rejeitado(auth_client, admin, operator):
    response = auth_client(admin).post(
        BASE,
        {
            "name": "Inválida",
            "service_user": str(operator.id),
            "scopes": ["voar"],
        },
        format="json",
    )
    assert response.status_code == 400
    assert "Escopos inválidos" in str(response.json())


def test_nao_admin_nao_gerencia_chaves(auth_client, operator):
    client = auth_client(operator)
    assert client.get(BASE).status_code == 403
    response = client.post(
        BASE,
        {"name": "x", "service_user": str(operator.id), "scopes": ["orders:read"]},
        format="json",
    )
    assert response.status_code == 403


def test_revogacao_imediata_e_auditoria(auth_client, admin, operator):
    from rest_framework.test import APIClient

    data = create_key(auth_client(admin), operator)
    client = auth_client(admin)
    response = client.post(f"{BASE}{data['id']}/revoke/")
    assert response.status_code == 200
    assert response.json()["revoked"] is True
    assert ApiKeyAuditLog.objects.filter(
        api_key_id=data["id"], action=ApiKeyAuditLog.Action.CREATED
    ).exists()
    assert ApiKeyAuditLog.objects.filter(
        api_key_id=data["id"], action=ApiKeyAuditLog.Action.REVOKED, actor=admin
    ).exists()

    raw_client = APIClient()
    raw_client.credentials(HTTP_X_API_KEY=data["key"])
    assert raw_client.get("/api/v1/inventory/plant-units/").status_code == 401

    reactivate = client.patch(f"{BASE}{data['id']}/", {"scopes": ["orders:read"]}, format="json")
    assert reactivate.status_code == 400


def test_valor_da_chave_nao_aparece_em_log(auth_client, admin, operator, caplog):
    data = create_key(auth_client(admin), operator)
    from rest_framework.test import APIClient

    caplog.set_level(logging.INFO)
    client = APIClient()
    client.credentials(HTTP_X_API_KEY=data["key"])
    client.get("/api/v1/inventory/plant-units/")
    assert data["key"] not in caplog.text
