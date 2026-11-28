"""Ferramentas expostas pelo servidor MCP e montagem do servidor."""

from __future__ import annotations

import logging

from django.utils import timezone
from rest_framework.exceptions import PermissionDenied, ValidationError

from apps.accounts.permissions import has_capability
from apps.integrations.models import McpAuditLog, McpSettings

logger = logging.getLogger(__name__)


def _service_user():
    return McpSettings.load().service_user


def _require(capability: str):
    settings_obj = McpSettings.load()
    if not settings_obj.enabled:
        raise PermissionDenied("Servidor MCP desabilitado pelo administrador.")
    user = settings_obj.service_user
    if user is None or not user.is_active:
        raise PermissionDenied("Usuário de serviço do MCP não configurado ou inativo.")
    if not has_capability(user, capability):
        raise PermissionDenied(
            f"O perfil do usuário de serviço não permite a capacidade {capability}."
        )
    return user


def _require_write() -> None:
    if not McpSettings.load().write_enabled:
        raise PermissionDenied("As ferramentas de escrita do MCP estão desabilitadas.")


def _audit(tool: str, params: dict, fn):
    user = _service_user()
    safe_params = {key: value for key, value in params.items() if "key" not in key.lower()}
    try:
        result = fn()
    except Exception as exc:  # noqa: BLE001 - registra e propaga
        McpAuditLog.objects.create(
            tool=tool,
            params=safe_params,
            service_user=user,
            success=False,
            detail=str(exc)[:500],
        )
        raise
    McpAuditLog.objects.create(tool=tool, params=safe_params, service_user=user, success=True)
    return result


def _asset_payload(asset) -> dict:
    return {
        "id": str(asset.id),
        "code": asset.code,
        "name": asset.name,
        "status": asset.status,
        "plant_unit": asset.line.department.plant_unit.name,
        "department": asset.line.department.name,
        "line": asset.line.name,
        "depth": asset.depth,
    }


def _order_payload(order) -> dict:
    return {
        "number": order.number,
        "title": order.title,
        "asset": order.asset.code,
        "asset_name": order.asset.name,
        "status": order.status,
        "priority": order.priority,
        "assignee": order.assignee.full_name if order.assignee_id else None,
        "due_date": order.due_date.isoformat() if order.due_date else None,
    }


# --------------------------------------------------------------------- consultas
def list_assets(query: str = "", limit: int = 20) -> list[dict]:
    """Lista ativos do inventário filtrando por nome ou código."""
    from apps.inventory.models import Asset

    _require("inventory.view")

    def run():
        queryset = Asset.objects.filter(is_archived=False).select_related(
            "line", "line__department", "line__department__plant_unit"
        )
        if query:
            from django.db.models import Q

            queryset = queryset.filter(Q(name__icontains=query) | Q(code__icontains=query))
        return [_asset_payload(asset) for asset in queryset[: max(1, min(limit, 100))]]

    return _audit("list_assets", {"query": query, "limit": limit}, run)


def list_orders(status: str = "", plant_unit: str = "", limit: int = 20) -> list[dict]:
    """Lista ordens de manutenção com filtros simples."""
    from apps.maintenance.models import OPEN_STATUSES, MaintenanceOrder

    _require("orders.view")

    def run():
        queryset = MaintenanceOrder.objects.select_related(
            "asset", "asset__line", "asset__line__department",
            "asset__line__department__plant_unit", "assignee",
        )
        if status:
            queryset = queryset.filter(status=status)
        else:
            queryset = queryset.filter(status__in=OPEN_STATUSES)
        if plant_unit:
            queryset = queryset.filter(
                asset__line__department__plant_unit__name__icontains=plant_unit
            )
        return [_order_payload(order) for order in queryset[: max(1, min(limit, 100))]]

    return _audit("list_orders", {"status": status, "plant_unit": plant_unit, "limit": limit}, run)


def get_dashboard_summary(plant_unit: str = "") -> dict:
    """Resumo de indicadores de manutenção."""
    from apps.maintenance import services
    from apps.maintenance.models import OPEN_STATUSES, MaintenanceOrder

    _require("dashboard.view")

    def run():
        queryset = MaintenanceOrder.objects.all()
        if plant_unit:
            queryset = queryset.filter(
                asset__line__department__plant_unit__name__icontains=plant_unit
            )
        summary = services.build_summary(queryset, {})
        summary["generated_at"] = timezone.now().isoformat()
        summary["open_orders"] = queryset.filter(status__in=OPEN_STATUSES).count()
        return summary

    return _audit("get_dashboard_summary", {"plant_unit": plant_unit}, run)


# ------------------------------------------------------------------------ escrita
def create_request(
    asset_code: str, title: str, description: str, priority: str = "media"
) -> dict:
    """Cria uma solicitação de manutenção via MCP."""
    from apps.inventory.models import Asset
    from apps.maintenance.services import create_order

    user = _require("orders.create")
    _require_write()

    def run():
        asset = Asset.objects.filter(code__iexact=asset_code.strip(), is_archived=False).first()
        if asset is None:
            raise ValidationError({"asset_code": "Ativo não encontrado ou arquivado."})
        order = create_order(
            asset=asset,
            title=title,
            description=description,
            priority=priority,
            actor=user,
        )
        return _order_payload(order)

    return _audit(
        "create_request",
        {"asset_code": asset_code, "title": title, "priority": priority},
        run,
    )


def update_order_status(
    order_number: str, new_status: str, executed_service: str = "", reason: str = ""
) -> dict:
    """Altera a situação de uma ordem via MCP, com as mesmas regras da interface."""
    from apps.maintenance.models import MaintenanceOrder
    from apps.maintenance.services import transition

    user = _require("orders.progress")
    _require_write()

    def run():
        raw = order_number.upper().replace("OM-", "")
        try:
            order = MaintenanceOrder.objects.get(pk=int(raw))
        except (ValueError, MaintenanceOrder.DoesNotExist) as exc:
            raise ValidationError({"order_number": "Ordem não encontrada."}) from exc
        transition(
            order,
            new_status,
            user,
            executed_service=executed_service,
            reason=reason,
        )
        return _order_payload(order)

    return _audit(
        "update_order_status",
        {"order_number": order_number, "new_status": new_status},
        run,
    )


TOOLS = [list_assets, list_orders, get_dashboard_summary, create_request, update_order_status]


def build_mcp_server():
    """Cria o servidor MCP com todas as ferramentas registradas."""
    from mcp.server.fastmcp import FastMCP

    server = FastMCP("CMMS-SENAI")
    for tool in TOOLS:
        server.tool()(tool)
    return server


def build_mcp_runtime():
    """Devolve a aplicação ASGI do MCP e o servidor (para o ciclo de vida)."""
    server = build_mcp_server()
    return server.streamable_http_app(), server
