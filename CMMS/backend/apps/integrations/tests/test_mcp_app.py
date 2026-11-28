"""Testes da montagem ASGI do servidor MCP.

A autenticação por chave é testada em `test_integrations.py`; aqui o foco é o roteamento
ASGI: caminhos da API vão para o Django e `/mcp` respeita o resultado da autorização.
"""

from __future__ import annotations

import asyncio
import json

import pytest

from apps.integrations import mcp_app


async def _invoke(app, *, path: str, headers: dict[str, str] | None = None):
    sent: list[dict] = []
    scope = {
        "type": "http",
        "path": path,
        "headers": [
            (key.lower().encode(), value.encode()) for key, value in (headers or {}).items()
        ],
    }

    async def receive():
        return {"type": "http.request", "body": b"", "more_body": False}

    async def send(message):
        sent.append(message)

    await app(scope, receive, send)
    return sent


def _body(sent: list[dict]) -> bytes:
    return b"".join(message.get("body", b"") for message in sent)


def _django_stub(reached: dict):
    async def django_app(scope, receive, send):
        reached["django"] = True
        await send({"type": "http.response.start", "status": 200, "headers": []})
        await send({"type": "http.response.body", "body": b"django"})

    return django_app


def test_non_mcp_paths_go_to_django():
    reached = {"django": False}
    app = mcp_app.build_asgi_app(_django_stub(reached))

    sent = asyncio.run(_invoke(app, path="/api/v1/health"))

    assert reached["django"] is True
    assert _body(sent) == b"django"


def test_mcp_disabled_returns_503(monkeypatch):
    monkeypatch.setattr(
        mcp_app,
        "authorize_mcp_header",
        lambda raw: (None, (503, "Servidor MCP desabilitado pelo administrador.")),
    )

    async def django_app(scope, receive, send):  # pragma: no cover - não deve ser chamado
        raise AssertionError("Django não deveria responder /mcp")

    app = mcp_app.build_asgi_app(django_app)
    sent = asyncio.run(_invoke(app, path="/mcp"))

    assert sent[0]["status"] == 503
    assert "desabilitado" in _body(sent).decode()


def test_mcp_without_credential_returns_401(monkeypatch):
    monkeypatch.setattr(
        mcp_app, "authorize_mcp_header", lambda raw: (None, (401, "Credencial ausente."))
    )

    async def django_app(scope, receive, send):  # pragma: no cover
        raise AssertionError("Django não deveria responder /mcp")

    app = mcp_app.build_asgi_app(django_app)
    sent = asyncio.run(_invoke(app, path="/mcp"))

    assert sent[0]["status"] == 401


def test_mcp_delegates_when_authorized(monkeypatch):
    monkeypatch.setattr(mcp_app, "authorize_mcp_header", lambda raw: (object(), None))

    async def fake_mcp(scope, receive, send):
        await send({"type": "http.response.start", "status": 200, "headers": []})
        await send({"type": "http.response.body", "body": json.dumps({"mcp": True}).encode()})

    monkeypatch.setattr(mcp_app, "_load_mcp_application", lambda: (fake_mcp, None))

    async def django_app(scope, receive, send):  # pragma: no cover
        raise AssertionError("Django não deveria responder /mcp")

    app = mcp_app.build_asgi_app(django_app)
    sent = asyncio.run(_invoke(app, path="/mcp", headers={"x-api-key": "ck_teste.segredo"}))

    assert sent[0]["status"] == 200
    assert json.loads(_body(sent)) == {"mcp": True}


def test_mcp_unavailable_when_sdk_missing(monkeypatch):
    monkeypatch.setattr(mcp_app, "authorize_mcp_header", lambda raw: (object(), None))
    monkeypatch.setattr(mcp_app, "_load_mcp_application", lambda: (None, None))

    async def django_app(scope, receive, send):  # pragma: no cover
        raise AssertionError("Django não deveria responder /mcp")

    app = mcp_app.build_asgi_app(django_app)
    sent = asyncio.run(_invoke(app, path="/mcp"))

    assert sent[0]["status"] == 503
    assert "indisponível" in _body(sent).decode()


@pytest.mark.parametrize(("status", "text"), [(503, "desabilitado"), (401, "ausente")])
def test_error_payload_is_json(monkeypatch, status, text):
    monkeypatch.setattr(
        mcp_app, "authorize_mcp_header", lambda raw: (None, (status, f"Credencial {text}."))
    )

    async def django_app(scope, receive, send):  # pragma: no cover
        raise AssertionError("Django não deveria responder /mcp")

    app = mcp_app.build_asgi_app(django_app)
    sent = asyncio.run(_invoke(app, path="/mcp"))

    assert sent[0]["status"] == status
    assert sent[0]["headers"][0][0] == b"content-type"
    assert json.loads(_body(sent))["detail"].startswith("Credencial")
