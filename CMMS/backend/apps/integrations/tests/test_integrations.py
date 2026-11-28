"""Testes das integrações: Power BI e servidor MCP."""

from __future__ import annotations

import pytest
from rest_framework.exceptions import PermissionDenied

from apps.accounts.models import Role
from apps.api_keys.models import ApiKey, generate_key
from apps.integrations import powerbi
from apps.integrations.mcp_app import authorize_mcp_header
from apps.integrations.mcp_server import (
    create_request,
    get_dashboard_summary,
    list_assets,
    list_orders,
    update_order_status,
)
from apps.integrations.models import McpAuditLog, McpSettings, PowerBiReport

pytestmark = pytest.mark.django_db


# --------------------------------------------------------------------- Power BI
def test_admin_creates_powerbi_report(admin_client):
    response = admin_client.post(
        "/api/v1/powerbi/reports/",
        {
            "name": "Manutenção mensal",
            "workspace_id": "ws-1",
            "report_id": "rp-1",
            "allowed_roles": [Role.ANALISTA],
        },
    )
    assert response.status_code == 201, response.data
    assert response.data["name"] == "Manutenção mensal"


def test_report_requires_identifiers(admin_client):
    response = admin_client.post(
        "/api/v1/powerbi/reports/", {"name": "Sem id", "workspace_id": "ws-1"}
    )
    assert response.status_code == 400
    assert "report_id" in response.data


def test_only_admin_manages_reports(analyst_client):
    response = analyst_client.post(
        "/api/v1/powerbi/reports/",
        {"name": "x", "workspace_id": "ws", "report_id": "rp"},
    )
    assert response.status_code == 403


def test_reports_are_filtered_by_role(
    admin_client, analyst_client, operator_client, maintenance_client
):
    admin_client.post(
        "/api/v1/powerbi/reports/",
        {
            "name": "Somente analistas",
            "workspace_id": "ws",
            "report_id": "rp",
            "allowed_roles": [Role.ANALISTA],
        },
    )
    assert analyst_client.get("/api/v1/powerbi/reports/").data["count"] == 1
    # manutenção tem visão de relatórios, mas não deste relatório restrito
    assert maintenance_client.get("/api/v1/powerbi/reports/").data["count"] == 0
    # operador não tem a capacidade de relatórios
    assert operator_client.get("/api/v1/powerbi/reports/").status_code == 403


def test_embed_token_requires_role_permission(admin_client, analyst_client, operator_client):
    created = admin_client.post(
        "/api/v1/powerbi/reports/",
        {
            "name": "Restrito",
            "workspace_id": "ws",
            "report_id": "rp",
            "allowed_roles": [Role.ANALISTA],
        },
    )
    report_id = created.data["id"]

    assert (
        operator_client.post(f"/api/v1/powerbi/reports/{report_id}/embed-token/").status_code
        == 403
    )


def test_embed_token_missing_configuration_returns_503(admin_client, analyst_client):
    created = admin_client.post(
        "/api/v1/powerbi/reports/",
        {"name": "Sem configuração", "workspace_id": "ws", "report_id": "rp"},
    )
    response = analyst_client.post(f"/api/v1/powerbi/reports/{created.data['id']}/embed-token/")
    assert response.status_code == 503
    assert response.data["detail"]


def test_embed_token_never_leaks_secrets(admin_client, analyst_client, monkeypatch):
    created = admin_client.post(
        "/api/v1/powerbi/reports/",
        {"name": "Ok", "workspace_id": "ws", "report_id": "rp"},
    )

    monkeypatch.setattr(
        "apps.integrations.views.powerbi.generate_embed_token",
        lambda report: {
            "embed_url": "https://app.powerbi.com/reportEmbed?reportId=rp",
            "embed_token": "token-de-embed",
            "expiration": "2030-01-01T00:00:00Z",
            "report_id": "rp",
            "workspace_id": "ws",
        },
    )
    response = analyst_client.post(f"/api/v1/powerbi/reports/{created.data['id']}/embed-token/")
    assert response.status_code == 200
    assert set(response.data) == {
        "embed_url",
        "embed_token",
        "expiration",
        "report_id",
        "workspace_id",
    }
    assert "client_secret" not in str(response.data)


def test_powerbi_client_requires_credentials(plant):
    report = PowerBiReport.objects.create(name="x", workspace_id="ws", report_id="rp")
    with pytest.raises(powerbi.PowerBiNotConfigured):
        powerbi.generate_embed_token(report)


# -------------------------------------------------------------------------- MCP
@pytest.fixture
def service_user(make_user):
    return make_user(role=Role.ANALISTA, email="ia-servico@cmms.test")


@pytest.fixture
def mcp_key(service_user):
    prefix, raw, key_hash = generate_key()
    ApiKey.objects.create(
        name="MCP",
        prefix=prefix,
        key_hash=key_hash,
        scopes=["inventory:read", "orders:read", "orders:write"],
        service_user=service_user,
    )
    return raw


@pytest.fixture
def mcp_enabled(service_user, admin_client):
    response = admin_client.patch(
        "/api/v1/mcp/settings/",
        {"enabled": True, "write_enabled": True, "service_user": service_user.id},
    )
    assert response.status_code == 200, response.data
    return response.data


def test_mcp_settings_require_service_user(admin_client):
    response = admin_client.patch("/api/v1/mcp/settings/", {"enabled": True})
    assert response.status_code == 400
    assert "service_user" in response.data


def test_mcp_settings_toggle(admin_client, service_user):
    response = admin_client.patch(
        "/api/v1/mcp/settings/",
        {"enabled": True, "service_user": service_user.id},
    )
    assert response.status_code == 200
    assert response.data["enabled"] is True
    assert McpSettings.load().enabled is True

    disabled = admin_client.patch("/api/v1/mcp/settings/", {"enabled": False})
    assert disabled.data["enabled"] is False


def test_mcp_authorization_requires_enabled_server():
    _, error = authorize_mcp_header(None)
    assert error[0] == 503


def test_mcp_authorization_requires_credential(admin_client, service_user):
    admin_client.patch("/api/v1/mcp/settings/", {"enabled": True, "service_user": service_user.id})

    _, error = authorize_mcp_header(None)
    assert error[0] == 401

    _, error = authorize_mcp_header("chave-errada")
    assert error[0] == 401


def test_mcp_credential_must_belong_to_service_user(admin_client, service_user, make_user):
    other = make_user(role=Role.ANALISTA, email="outro@cmms.test")
    prefix, raw, key_hash = generate_key()
    ApiKey.objects.create(
        name="de outro usuário",
        prefix=prefix,
        key_hash=key_hash,
        scopes=["orders:read"],
        service_user=other,
    )
    admin_client.patch("/api/v1/mcp/settings/", {"enabled": True, "service_user": service_user.id})

    api_key, error = authorize_mcp_header(raw)
    assert api_key is None
    assert error[0] == 403


def test_mcp_valid_credential_is_authorized(admin_client, service_user, mcp_key, mcp_enabled):
    api_key, error = authorize_mcp_header(mcp_key)
    assert error is None
    assert api_key.service_user_id == service_user.id


def test_mcp_rejects_revoked_credential(admin_client, service_user, mcp_key, mcp_enabled):
    from django.utils import timezone

    ApiKey.objects.filter(service_user=service_user).update(revoked_at=timezone.now())
    api_key, error = authorize_mcp_header(mcp_key)
    assert api_key is None
    assert error[0] == 401


def test_mcp_read_tools_respect_permissions(mcp_enabled, plant):
    assets = list_assets(query="Ativ")
    assert assets[0]["code"] == "AT-001"

    orders = list_orders()
    assert orders == []

    summary = get_dashboard_summary()
    assert summary["total"] == 0


def test_mcp_tools_denied_when_server_disabled(service_user):
    McpSettings.objects.update_or_create(
        pk=1, defaults={"enabled": False, "service_user": service_user}
    )
    with pytest.raises(PermissionDenied):
        list_assets()


def test_mcp_write_tool_blocked_when_disabled(admin_client, service_user, plant):
    admin_client.patch(
        "/api/v1/mcp/settings/",
        {"enabled": True, "write_enabled": False, "service_user": service_user.id},
    )
    with pytest.raises(PermissionDenied):
        create_request(asset_code="AT-001", title="Via IA", description="Teste")


def test_mcp_create_request_when_write_enabled(mcp_enabled, plant):
    result = create_request(
        asset_code="AT-001", title="Solicitação via IA", description="Criada pelo MCP"
    )
    assert result["number"].startswith("OM-")
    assert result["asset"] == "AT-001"
    assert McpAuditLog.objects.filter(tool="create_request", success=True).exists()


def test_mcp_update_order_status_uses_same_rules(mcp_enabled, analyst_client, plant):
    created = analyst_client.post(
        "/api/v1/orders/",
        {
            "asset": str(plant["asset"].id),
            "title": "Ordem existente",
            "description": "Teste",
            "priority": "media",
            "due_date": "2030-01-01",
        },
    )
    number = created.data["number"]

    from rest_framework.exceptions import ValidationError

    with pytest.raises(ValidationError):
        update_order_status(order_number=number, new_status="situacao-inexistente")

    result = update_order_status(order_number=number, new_status="em_execucao")
    assert result["status"] == "em_execucao"


def test_mcp_invalid_asset_returns_validation_error(mcp_enabled):
    from rest_framework.exceptions import ValidationError

    with pytest.raises(ValidationError):
        create_request(asset_code="NAO-EXISTE", title="x", description="y")


def test_mcp_audit_is_recorded_without_credentials(mcp_enabled, plant, mcp_key):
    list_assets(query="Ativ")
    log = McpAuditLog.objects.first()
    assert log.tool == "list_assets"
    assert mcp_key not in str(log.params)
    assert "key" not in str(log.params).lower() or mcp_key not in str(log.params)


def test_admin_queries_mcp_audit(admin_client, mcp_enabled, plant):
    list_assets(query="Ativ")
    response = admin_client.get("/api/v1/mcp/audit/?tool=list_assets")
    assert response.status_code == 200
    assert response.data["count"] == 1
    assert response.data["results"][0]["success"] is True


def test_mcp_tools_listing_is_admin_only(operator_client, admin_client):
    assert operator_client.get("/api/v1/mcp/tools/").status_code == 403
    response = admin_client.get("/api/v1/mcp/tools/")
    assert response.status_code == 200
    names = {tool["name"] for tool in response.data}
    assert {"list_assets", "list_orders", "get_dashboard_summary", "create_request"} <= names
