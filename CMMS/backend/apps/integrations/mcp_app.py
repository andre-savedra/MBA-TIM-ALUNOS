"""Montagem ASGI do servidor MCP com autenticação por chave de API."""

from __future__ import annotations

import hmac
import json
import logging

from asgiref.sync import sync_to_async

logger = logging.getLogger(__name__)

MCP_PATH_PREFIX = "/mcp"


def authorize_mcp_header(raw_key: str | None):
    """Valida a credencial do cliente MCP.

    Devolve ``(api_key, None)`` quando autorizado ou ``(None, (status, mensagem))``.
    """
    from apps.api_keys.models import ApiKey, hash_key
    from apps.integrations.models import McpSettings

    config = McpSettings.load()
    if not config.enabled:
        return None, (503, "Servidor MCP desabilitado pelo administrador.")

    if not raw_key or "." not in raw_key:
        return None, (401, "Credencial ausente ou inválida.")

    prefix, _ = raw_key.split(".", 1)
    api_key = ApiKey.objects.select_related("service_user").filter(prefix=prefix).first()
    if api_key is None:
        return None, (401, "Credencial inválida.")
    if not hmac.compare_digest(api_key.key_hash, hash_key(raw_key)):
        return None, (401, "Credencial inválida.")
    if api_key.is_revoked or api_key.is_expired:
        return None, (401, "Credencial revogada ou expirada.")
    if config.service_user_id != api_key.service_user_id:
        return None, (403, "A credencial não pertence ao usuário de serviço do MCP.")
    if not api_key.service_user.is_active:
        return None, (401, "Usuário de serviço desativado.")

    return api_key, None


def _header_map(scope) -> dict[str, str]:
    return {
        key.decode("latin-1").lower(): value.decode("latin-1")
        for key, value in scope.get("headers", [])
    }


async def _send_json(send, status: int, payload: dict) -> None:
    body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    await send(
        {
            "type": "http.response.start",
            "status": status,
            "headers": [
                (b"content-type", b"application/json; charset=utf-8"),
                (b"content-length", str(len(body)).encode()),
            ],
        }
    )
    await send({"type": "http.response.body", "body": body})


def _load_mcp_application():
    """Monta (aplicação ASGI, servidor MCP) ou (None, None) se o SDK falhar."""
    try:
        from apps.integrations.mcp_server import build_mcp_runtime

        return build_mcp_runtime()
    except Exception:  # noqa: BLE001 - MCP é opcional; a API deve continuar de pé
        logger.exception("Falha ao montar o servidor MCP; /mcp ficará indisponível.")
        return None, None


def build_asgi_app(django_application):
    """Combina o ASGI do Django com o servidor MCP em ``/mcp``."""
    mcp_application, mcp_server = _load_mcp_application()

    async def application(scope, receive, send):
        if scope.get("type") == "lifespan":
            return await _handle_lifespan(receive, send)

        if scope.get("type") in {"http", "websocket"} and str(
            scope.get("path", "")
        ).startswith(MCP_PATH_PREFIX):
            headers = _header_map(scope)
            api_key, error = await sync_to_async(authorize_mcp_header)(
                headers.get("x-api-key")
            )
            if error is not None:
                status, message = error
                await _send_json(send, status, {"detail": message})
                return
            if mcp_application is None:
                await _send_json(
                    send, 503, {"detail": "Servidor MCP indisponível nesta instalação."}
                )
                return
            return await mcp_application(scope, receive, send)

        return await django_application(scope, receive, send)

    async def _handle_lifespan(receive, send):
        """Inicia o gerenciador de sessões do MCP junto com o ciclo de vida ASGI."""
        message = await receive()
        if message.get("type") != "lifespan.startup":
            return

        manager = None
        if mcp_server is not None:
            manager = mcp_server.session_manager.run()
            await manager.__aenter__()

        await send({"type": "lifespan.startup.complete"})
        shutdown = await receive()
        if shutdown.get("type") == "lifespan.shutdown":
            if manager is not None:
                await manager.__aexit__(None, None, None)
            await send({"type": "lifespan.shutdown.complete"})

    return application
