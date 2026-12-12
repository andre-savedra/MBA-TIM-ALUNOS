from __future__ import annotations

import json

import pytest
from django.test import override_settings

from apps.api_keys.models import ApiKey
from apps.integrations.models import McpAuditLog, McpSettings, PowerBiReport
from apps.integrations.powerbi import PowerBiClient
from tests.factories import MaintenanceFactory, OperatorFactory, UserFactory

pytestmark = pytest.mark.django_db

REPORTS = "/api/v1/powerbi/reports/"
MCP_SETTINGS = "/api/v1/integrations/mcp/settings/"
MCP_AUDIT = "/api/v1/integrations/mcp/audit/"
MCP = "/mcp"


class FakeResponse:
    def __init__(self, status_code=200, payload=None):
        self.status_code = status_code
        self._payload = payload or {}

    def json(self):
        return self._payload


@pytest.fixture
def report(db):  # noqa: ANN001, ARG001
    return PowerBiReport.objects.create(
        name="Indicadores de Manutenção",
        workspace_id="workspace-1",
        report_id="report-1",
        authorized_roles=["analista_manutencao", "admin", "manutencao"],
    )


@pytest.fixture
def service_user(db):  # noqa: ANN001, ARG001
    return UserFactory(
        email="ia-servico@cmms.local",
        role="analista_manutencao",
        is_service_account=True,
    )


@pytest.fixture
def api_key(service_user):
    key, raw = ApiKey.generate(
        name="MCP IA",
        service_user=service_user,
        scopes=["orders:read", "orders:write", "inventory:read", "inventory:write"],
    )
    return key, raw


@pytest.fixture
def mcp_enabled(service_user, api_key):  # noqa: ANN001
    McpSettings.objects.update_or_create(
        id=1,
        defaults={"enabled": True, "write_enabled": False, "service_user": service_user},
    )
    return service_user


def test_admin_cadastra_relatorio_e_campo_obrigatorio(auth_client, admin):
    client = auth_client(admin)
    response = client.post(
        REPORTS,
        {
            "name": "Produção",
            "workspace_id": "w1",
            "report_id": "r1",
            "authorized_roles": ["analista_manutencao"],
        },
        format="json",
    )
    assert response.status_code == 201
    missing = client.post(
        REPORTS,
        {"name": "Sem id", "workspace_id": "w1", "authorized_roles": ["admin"]},
        format="json",
    )
    assert missing.status_code == 400
    assert "report_id" in missing.json()


def test_nao_admin_nao_configura_relatorio(auth_client, operator):
    response = auth_client(operator).post(
        REPORTS,
        {"name": "X", "workspace_id": "w", "report_id": "r", "authorized_roles": ["admin"]},
        format="json",
    )
    assert response.status_code == 403


def test_listagem_filtra_por_perfil(auth_client, report, operator, analyst, admin):
    assert auth_client(operator).get(REPORTS).json()["count"] == 0
    assert auth_client(analyst).get(REPORTS).json()["count"] == 1
    assert auth_client(admin).get(REPORTS).json()["count"] == 1
    assert auth_client(operator).get(f"{REPORTS}{report.id}/").status_code == 403


def test_embed_token_sem_autenticacao_e_sem_permissao(api_client, auth_client, report):
    assert api_client.post(f"{REPORTS}{report.id}/embed-token/").status_code == 401
    operator = OperatorFactory()
    response = auth_client(operator).post(f"{REPORTS}{report.id}/embed-token/")
    assert response.status_code == 403


@override_settings(POWERBI_TENANT_ID="", POWERBI_CLIENT_ID="", POWERBI_CLIENT_SECRET="")
def test_embed_token_sem_configuracao(auth_client, admin, report):
    response = auth_client(admin).post(f"{REPORTS}{report.id}/embed-token/")
    assert response.status_code == 503
    assert response.json()["configured"] is False


@override_settings(
    POWERBI_TENANT_ID="tenant",
    POWERBI_CLIENT_ID="client",
    POWERBI_CLIENT_SECRET="super-secret",
    POWERBI_API_BASE="https://api.powerbi.example/v1.0/myorg",
)
def test_embed_token_retorna_apenas_o_necessario(auth_client, admin, report, monkeypatch):
    PowerBiClient.clear_cache()
    calls = {"auth": 0, "embed": 0}

    def fake_post(url, **kwargs):  # noqa: ANN001, ARG001
        if "oauth2" in url:
            calls["auth"] += 1
            return FakeResponse(200, {"access_token": "app-token", "expires_in": 3600})
        calls["embed"] += 1
        return FakeResponse(200, {"token": "embed-token", "expiration": "2099-01-01T00:00:00Z"})

    monkeypatch.setattr("apps.integrations.powerbi.requests.post", fake_post)
    client = auth_client(admin)
    first = client.post(f"{REPORTS}{report.id}/embed-token/")
    assert first.status_code == 200
    body = first.json()
    assert set(body) == {"embed_url", "embed_token", "expiration"}
    assert body["embed_token"] == "embed-token"
    assert "super-secret" not in json.dumps(body)
    assert "app-token" not in json.dumps(body)
    second = client.post(f"{REPORTS}{report.id}/embed-token/")
    assert second.status_code == 200
    assert calls == {"auth": 1, "embed": 1}


@override_settings(
    POWERBI_TENANT_ID="tenant",
    POWERBI_CLIENT_ID="client",
    POWERBI_CLIENT_SECRET="secret",
)
def test_embed_token_powerbi_indisponivel(auth_client, admin, report, monkeypatch):
    PowerBiClient.clear_cache()
    monkeypatch.setattr(
        "apps.integrations.powerbi.requests.post",
        lambda *args, **kwargs: FakeResponse(200, {"access_token": "x", "expires_in": 3600}),
    )
    monkeypatch.setattr(
        "apps.integrations.powerbi.requests.post",
        lambda *args, **kwargs: FakeResponse(500, {}),
    )
    response = auth_client(admin).post(f"{REPORTS}{report.id}/embed-token/")
    assert response.status_code == 502
    assert "indisponível" in response.json()["detail"].lower()


def test_habilitar_mcp_sem_usuario_de_servico(auth_client, admin):
    client = auth_client(admin)
    response = client.patch(MCP_SETTINGS, {"enabled": True}, format="json")
    assert response.status_code == 400
    assert "service_user" in response.json()


def test_habilitar_mcp_com_usuario_comum_rejeitado(auth_client, admin):
    common = OperatorFactory()
    response = auth_client(admin).patch(
        MCP_SETTINGS,
        {"enabled": True, "service_user": str(common.id)},
        format="json",
    )
    assert response.status_code == 400


def test_habilitar_mcp_com_usuario_de_servico(auth_client, admin, service_user):
    client = auth_client(admin)
    response = client.patch(
        MCP_SETTINGS,
        {"enabled": True, "service_user": str(service_user.id), "write_enabled": True},
        format="json",
    )
    assert response.status_code == 200
    body = response.json()
    assert body["enabled"] is True
    assert body["service_user_email"] == service_user.email
    assert McpSettings.get_solo().enabled is True


def test_mcp_aceita_post_sem_csrf_com_chave(api_key, mcp_enabled):  # noqa: ARG001
    from django.test import Client

    _, raw = api_key
    client = Client(enforce_csrf_checks=True)
    response = client.post(
        MCP,
        data='{"jsonrpc":"2.0","id":1,"method":"initialize","params":{}}',
        content_type="application/json",
        HTTP_X_API_KEY=raw,
    )
    assert response.status_code == 200


def test_mcp_exige_autenticacao(api_client):
    response = api_client.post(
        MCP, {"jsonrpc": "2.0", "id": 1, "method": "tools/list"}, format="json"
    )
    assert response.status_code == 401


def test_mcp_desabilitado_recusa(api_client, api_key):
    _, raw = api_key
    response = api_client.post(
        MCP,
        {"jsonrpc": "2.0", "id": 1, "method": "tools/list"},
        format="json",
        HTTP_X_API_KEY=raw,
    )
    assert response.status_code == 403
    assert "desabilitado" in response.json()["detail"]


def test_mcp_initialize_e_tools_list(api_client, mcp_enabled, api_key):
    _, raw = api_key
    init = api_client.post(
        MCP,
        {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}},
        format="json",
        HTTP_X_API_KEY=raw,
    )
    assert init.status_code == 200
    assert init.json()["result"]["serverInfo"]["name"] == "cmms-senai"
    listing = api_client.post(
        MCP,
        {"jsonrpc": "2.0", "id": 2, "method": "tools/list"},
        format="json",
        HTTP_X_API_KEY=raw,
    )
    names = {tool["name"] for tool in listing.json()["result"]["tools"]}
    assert names == {
        "list_assets",
        "list_orders",
        "get_dashboard_summary",
        "create_request",
        "update_order_status",
    }


def test_mcp_tools_consulta_e_auditoria(api_client, mcp_enabled, api_key):
    from tests.factories import AssetFactory

    asset = AssetFactory(name="Torno CNC")
    _, raw = api_key
    response = api_client.post(
        MCP,
        {
            "jsonrpc": "2.0",
            "id": 3,
            "method": "tools/call",
            "params": {"name": "list_assets", "arguments": {"query": "Torno"}},
        },
        format="json",
        HTTP_X_API_KEY=raw,
    )
    assert response.status_code == 200
    result = response.json()["result"]
    assert result["isError"] is False
    payload = json.loads(result["content"][0]["text"])
    assert payload["assets"][0]["name"] == "Torno CNC"
    audit = McpAuditLog.objects.get(tool="list_assets")
    assert audit.result == "success"
    assert audit.service_user == mcp_enabled
    assert raw not in json.dumps(audit.params)
    assert asset.name in payload["assets"][0]["name"]


def test_mcp_escrita_bloqueada(api_client, mcp_enabled, api_key):
    from tests.factories import AssetFactory

    asset = AssetFactory()
    _, raw = api_key
    response = api_client.post(
        MCP,
        {
            "jsonrpc": "2.0",
            "id": 4,
            "method": "tools/call",
            "params": {
                "name": "create_request",
                "arguments": {"asset_id": str(asset.id), "description": "Falha"},
            },
        },
        format="json",
        HTTP_X_API_KEY=raw,
    )
    result = response.json()["result"]
    assert result["isError"] is True
    assert "desabilitadas" in result["content"][0]["text"]
    assert McpAuditLog.objects.get(tool="create_request").result == "denied"


def test_mcp_escrita_habilitada_cria_solicitacao(api_client, mcp_enabled, api_key):
    from apps.maintenance.models import MaintenanceOrder
    from tests.factories import AssetFactory

    McpSettings.objects.filter(id=1).update(write_enabled=True)
    asset = AssetFactory()
    _, raw = api_key
    response = api_client.post(
        MCP,
        {
            "jsonrpc": "2.0",
            "id": 5,
            "method": "tools/call",
            "params": {
                "name": "create_request",
                "arguments": {"asset_id": str(asset.id), "description": "Falha via IA"},
            },
        },
        format="json",
        HTTP_X_API_KEY=raw,
    )
    result = response.json()["result"]
    assert result["isError"] is False
    order = MaintenanceOrder.objects.get()
    assert order.status == "solicitada"
    assert order.created_by == mcp_enabled
    assert McpAuditLog.objects.get(tool="create_request").result == "success"


def test_mcp_dados_invalidos(api_client, mcp_enabled, api_key):
    McpSettings.objects.filter(id=1).update(write_enabled=True)
    _, raw = api_key
    response = api_client.post(
        MCP,
        {
            "jsonrpc": "2.0",
            "id": 6,
            "method": "tools/call",
            "params": {
                "name": "create_request",
                "arguments": {
                    "asset_id": "00000000-0000-0000-0000-000000000000",
                    "description": "X",
                },
            },
        },
        format="json",
        HTTP_X_API_KEY=raw,
    )
    result = response.json()["result"]
    assert result["isError"] is True
    assert "inexistente" in result["content"][0]["text"].lower()
    assert McpAuditLog.objects.get(tool="create_request").result == "error"


def test_mcp_negacao_por_perfil(api_client, api_key):
    mechanic = MaintenanceFactory(is_service_account=True)
    McpSettings.objects.update_or_create(
        id=1, defaults={"enabled": True, "write_enabled": True, "service_user": mechanic}
    )
    key, raw = ApiKey.generate(
        name="MCP Manutenção", service_user=mechanic, scopes=["inventory:read"]
    )
    from tests.factories import AssetFactory

    asset = AssetFactory()
    response = api_client.post(
        MCP,
        {
            "jsonrpc": "2.0",
            "id": 7,
            "method": "tools/call",
            "params": {
                "name": "create_request",
                "arguments": {"asset_id": str(asset.id), "description": "X"},
            },
        },
        format="json",
        HTTP_X_API_KEY=raw,
    )
    assert response.json()["result"]["isError"] is True
    assert McpAuditLog.objects.get(tool="create_request").result == "denied"


def test_mcp_auditoria_filtros_e_credenciais(auth_client, admin, api_client, mcp_enabled, api_key):
    _, raw = api_key
    api_client.post(
        MCP,
        {
            "jsonrpc": "2.0",
            "id": 8,
            "method": "tools/call",
            "params": {"name": "list_assets", "arguments": {"token": raw, "query": "x"}},
        },
        format="json",
        HTTP_X_API_KEY=raw,
    )
    audit = McpAuditLog.objects.get()
    assert audit.params["token"] == "***"
    assert raw not in json.dumps(audit.params)
    client = auth_client(admin)
    listing = client.get(MCP_AUDIT, {"tool": "list_assets", "result": "success"}).json()
    assert listing["count"] == 1
    invalid = client.get(MCP_AUDIT, {"result": "invalido"})
    assert invalid.status_code == 400


def test_mcp_metodo_desconhecido(api_client, mcp_enabled, api_key):
    _, raw = api_key
    response = api_client.post(
        MCP,
        {"jsonrpc": "2.0", "id": 9, "method": "inexistente"},
        format="json",
        HTTP_X_API_KEY=raw,
    )
    assert response.status_code == 200
    assert response.json()["error"]["code"] == -32601
