"""Testes da matriz de permissões por perfil."""

from __future__ import annotations

import pytest

from apps.accounts.models import Role
from apps.accounts.permissions import CAPABILITIES, capabilities_for, has_capability

pytestmark = pytest.mark.django_db


def test_admin_has_every_capability(make_user):
    admin = make_user(role=Role.ADMIN)
    assert set(capabilities_for(admin)) == set(CAPABILITIES)


def test_operator_cannot_assign_or_close(make_user):
    operator = make_user(role=Role.OPERADOR)
    assert has_capability(operator, "orders.create")
    assert not has_capability(operator, "orders.assign")
    assert not has_capability(operator, "orders.close")
    assert not has_capability(operator, "admin.users")


def test_maintenance_can_progress_but_not_assign(make_user):
    maintenance = make_user(role=Role.MANUTENCAO)
    assert has_capability(maintenance, "orders.progress")
    assert not has_capability(maintenance, "orders.assign")
    assert not has_capability(maintenance, "inventory.manage")


def test_analyst_can_manage_inventory_and_orders(make_user):
    analyst = make_user(role=Role.ANALISTA)
    assert has_capability(analyst, "inventory.manage")
    assert has_capability(analyst, "orders.assign")
    assert not has_capability(analyst, "admin.apikeys")


def test_inactive_user_has_no_capabilities(make_user):
    user = make_user(role=Role.ADMIN, is_active=False)
    assert not has_capability(user, "admin.users")


def test_operator_cannot_approve_order(operator_client, analyst_client, plant, operator_user):
    created = operator_client.post(
        "/api/v1/orders/",
        {
            "asset": str(plant["asset"].id),
            "title": "Vazamento",
            "description": "Vazamento de óleo",
            "priority": "alta",
        },
    )
    assert created.status_code == 201
    order_id = created.data["id"]

    assert operator_client.post(f"/api/v1/orders/{order_id}/approve/", {}).status_code == 403
    assert analyst_client.post(f"/api/v1/orders/{order_id}/approve/", {}).status_code == 200


def test_maintenance_cannot_assign_to_someone_else(
    maintenance_client, analyst_client, operator_user, maintenance_user, plant
):
    created = analyst_client.post(
        "/api/v1/orders/",
        {
            "asset": str(plant["asset"].id),
            "title": "Troca de rolamento",
            "description": "Ruído no rolamento",
            "priority": "media",
        },
    )
    order_id = created.data["id"]

    response = maintenance_client.post(
        f"/api/v1/orders/{order_id}/assign/", {"assignee": operator_user.id}
    )
    assert response.status_code == 403

    claim = maintenance_client.post(f"/api/v1/orders/{order_id}/claim/", {})
    assert claim.status_code == 200
    assert claim.data["assignee"] == maintenance_user.id


def test_operator_cannot_access_admin_endpoints(operator_client):
    assert operator_client.get("/api/v1/users/").status_code == 403
    assert operator_client.get("/api/v1/api-keys/").status_code == 403
    assert operator_client.get("/api/v1/mcp/settings/").status_code == 403


def test_anonymous_is_rejected(api_client):
    assert api_client.get("/api/v1/orders/").status_code == 401
    assert api_client.get("/api/v1/inventory/assets/").status_code == 401


def test_assignable_users_listing(analyst_client, operator_client, maintenance_user):
    response = analyst_client.get("/api/v1/users/assignable/")
    assert response.status_code == 200
    emails = {item["email"] for item in response.data}
    assert maintenance_user.email in emails
    assert "password" not in str(response.data)

    assert operator_client.get("/api/v1/users/assignable/").status_code == 403
