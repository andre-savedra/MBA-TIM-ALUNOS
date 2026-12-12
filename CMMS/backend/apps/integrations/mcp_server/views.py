from __future__ import annotations

import hmac
import json
import logging
import time

from django.http import JsonResponse
from django.utils import timezone
from django.utils.decorators import method_decorator
from django.views import View
from django.views.decorators.csrf import csrf_exempt
from rest_framework.exceptions import PermissionDenied, ValidationError

from apps.api_keys.models import ApiKey, hash_key
from apps.integrations.mcp_server.tools import (
    TOOL_DEFINITIONS,
    execute_tool,
    serialize_tool_result,
)
from apps.integrations.models import McpAuditLog, McpSettings

logger = logging.getLogger(__name__)

PROTOCOL_VERSION = "2024-11-05"
SERVER_INFO = {"name": "cmms-senai", "version": "0.1.0"}
SENSITIVE_KEYS = {"token", "key", "secret", "password", "authorization", "api_key"}


def sanitize(value, depth: int = 0):  # noqa: ANN001, ANN201
    if depth > 6:
        return "..."
    if isinstance(value, dict):
        return {
            key: (
                "***"
                if any(marker in key.lower() for marker in SENSITIVE_KEYS)
                else sanitize(item, depth + 1)
            )
            for key, item in value.items()
        }
    if isinstance(value, list):
        return [sanitize(item, depth + 1) for item in value]
    if isinstance(value, str) and len(value) > 500:
        return value[:500] + "..."
    return value


def _auth(request):  # noqa: ANN001, ANN202
    raw = request.headers.get("X-API-Key", "").strip()
    if not raw:
        authorization = request.headers.get("Authorization", "").strip()
        if authorization.lower().startswith("bearer "):
            raw = authorization[7:].strip()
    if not raw:
        return None, "Credencial MCP ausente."
    candidate = hash_key(raw)
    key = ApiKey.objects.select_related("service_user").filter(key_hash=candidate).first()
    if key is None or not hmac.compare_digest(key.key_hash, candidate):
        return None, "Credencial MCP inválida."
    if key.is_revoked or key.is_expired or not key.service_user.is_active:
        return None, "Credencial MCP inválida."
    ApiKey.objects.filter(pk=key.pk).update(last_used_at=timezone.now())
    return key, ""


def _rpc_error(request_id, code: int, message: str, http_status: int = 200):  # noqa: ANN001
    return JsonResponse(
        {"jsonrpc": "2.0", "id": request_id, "error": {"code": code, "message": message}},
        status=http_status,
    )


@method_decorator(csrf_exempt, name="dispatch")
class McpEndpointView(View):
    """Endpoint MCP em ``/mcp`` (JSON-RPC 2.0 sobre HTTP, servido pelo ASGI Django)."""

    def get(self, request):  # noqa: ANN001
        return JsonResponse(
            {"detail": "Use POST com JSON-RPC 2.0. Transporte HTTP sem SSE."},
            status=405,
        )

    def post(self, request):  # noqa: ANN001
        key, auth_error = _auth(request)
        if key is None:
            response = JsonResponse({"detail": auth_error}, status=401)
            response["WWW-Authenticate"] = "Bearer"
            return response
        settings_obj = McpSettings.get_solo()
        if not settings_obj.enabled:
            return JsonResponse({"detail": "Servidor MCP desabilitado."}, status=403)
        if settings_obj.service_user_id != key.service_user_id:
            return JsonResponse(
                {"detail": "A credencial não pertence ao usuário de serviço do MCP."},
                status=403,
            )
        service_user = settings_obj.service_user
        if not service_user.is_active:
            return JsonResponse({"detail": "Usuário de serviço inativo."}, status=403)

        try:
            body = json.loads(request.body.decode("utf-8"))
        except (json.JSONDecodeError, UnicodeDecodeError):
            return _rpc_error(None, -32700, "JSON inválido.", http_status=400)
        if not isinstance(body, dict) or body.get("jsonrpc") != "2.0":
            return _rpc_error(None, -32600, "Requisição JSON-RPC inválida.", http_status=400)

        request_id = body.get("id")
        method = body.get("method", "")
        params = body.get("params") or {}

        if method == "initialize":
            return JsonResponse(
                {
                    "jsonrpc": "2.0",
                    "id": request_id,
                    "result": {
                        "protocolVersion": PROTOCOL_VERSION,
                        "capabilities": {"tools": {"listChanged": False}},
                        "serverInfo": SERVER_INFO,
                    },
                }
            )
        if method == "notifications/initialized":
            return JsonResponse({"jsonrpc": "2.0", "id": request_id, "result": {}})
        if method == "ping":
            return JsonResponse({"jsonrpc": "2.0", "id": request_id, "result": {}})
        if method == "tools/list":
            return JsonResponse(
                {
                    "jsonrpc": "2.0",
                    "id": request_id,
                    "result": {
                        "tools": TOOL_DEFINITIONS,
                        "write_enabled": settings_obj.write_enabled,
                    },
                }
            )
        if method == "tools/call":
            return self._call_tool(request_id, params, service_user, settings_obj.write_enabled)
        return _rpc_error(request_id, -32601, f"Método não suportado: {method}")

    def _call_tool(self, request_id, params: dict, service_user, write_enabled: bool):  # noqa: ANN001
        name = params.get("name")
        arguments = params.get("arguments") or {}
        if not name:
            return _rpc_error(request_id, -32602, "Informe o nome da ferramenta.")
        started = time.monotonic()
        result_status = McpAuditLog.Result.SUCCESS
        detail = ""
        try:
            result = execute_tool(
                name,
                arguments if isinstance(arguments, dict) else {},
                service_user,
                write_enabled=write_enabled,
            )
            payload = {
                "content": [{"type": "text", "text": serialize_tool_result(result)}],
                "isError": False,
            }
        except PermissionDenied as exc:
            result_status = McpAuditLog.Result.DENIED
            detail = str(exc.detail) if hasattr(exc, "detail") else str(exc)
            payload = {"content": [{"type": "text", "text": detail}], "isError": True}
        except ValidationError as exc:
            result_status = McpAuditLog.Result.ERROR
            detail = json.dumps(exc.detail, ensure_ascii=False, default=str)
            payload = {"content": [{"type": "text", "text": detail}], "isError": True}
        except Exception:  # noqa: BLE001
            logger.exception("Erro ao executar ferramenta MCP %s", name)
            result_status = McpAuditLog.Result.ERROR
            detail = "Erro interno ao executar a ferramenta."
            payload = {"content": [{"type": "text", "text": detail}], "isError": True}
        duration = int((time.monotonic() - started) * 1000)
        try:
            McpAuditLog.objects.create(
                tool=str(name),
                params=sanitize(arguments),
                service_user=service_user,
                result=result_status,
                detail=detail[:2000],
                duration_ms=duration,
            )
        except Exception:  # noqa: BLE001
            logger.exception("Falha ao gravar auditoria MCP")
        return JsonResponse({"jsonrpc": "2.0", "id": request_id, "result": payload})
