from __future__ import annotations

import json
from datetime import date

from django.db.models import Q
from rest_framework.exceptions import PermissionDenied, ValidationError

from apps.accounts.permissions import has_capability
from apps.inventory.models import Asset
from apps.maintenance.models import MaintenanceOrder
from apps.maintenance.services import (
    create_request,
    dashboard_summary,
    transition,
    with_due_state,
)

TOOL_DEFINITIONS = [
    {
        "name": "list_assets",
        "description": (
            "Lista ou busca ativos do inventário com hierarquia e situação operacional."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "query": {"type": "string", "description": "Trecho do nome ou código do ativo."},
                "limit": {"type": "integer", "minimum": 1, "maximum": 100, "default": 20},
            },
        },
    },
    {
        "name": "list_orders",
        "description": "Lista ordens de manutenção, com filtros por situação e unidade fabril.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "status": {
                    "type": "string",
                    "description": "Situações separadas por vírgula (padrão: abertas).",
                },
                "plant_unit": {"type": "string", "description": "UUID da unidade fabril."},
                "assignee": {"type": "string", "description": "UUID do responsável."},
                "limit": {"type": "integer", "minimum": 1, "maximum": 100, "default": 20},
            },
        },
    },
    {
        "name": "get_dashboard_summary",
        "description": "Retorna os indicadores resumidos do painel de manutenção.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "plant_unit": {"type": "string"},
                "line": {"type": "string"},
            },
        },
    },
    {
        "name": "create_request",
        "description": "Cria uma solicitação de manutenção (requer escrita MCP habilitada).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "asset_id": {"type": "string"},
                "description": {"type": "string"},
                "priority": {
                    "type": "string",
                    "enum": ["baixa", "media", "alta", "critica"],
                },
            },
            "required": ["asset_id", "description"],
        },
    },
    {
        "name": "update_order_status",
        "description": (
            "Movimenta uma ordem de manutenção usando as mesmas regras da interface "
            "(requer escrita MCP habilitada)."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "order_id": {"type": "string"},
                "status": {
                    "type": "string",
                    "enum": ["aberta", "em_execucao", "encerrada", "cancelada"],
                },
                "due_date": {"type": "string", "description": "AAAA-MM-DD"},
                "executed_service": {"type": "string"},
                "hours_worked": {"type": "number"},
                "cancel_reason": {"type": "string"},
            },
            "required": ["order_id", "status"],
        },
    },
]

WRITE_TOOLS = {"create_request", "update_order_status"}


def _require(user, capability: str) -> None:  # noqa: ANN001
    if not has_capability(user, capability):
        raise PermissionDenied("O usuário de serviço não possui permissão para esta ferramenta.")


def _order_payload(order: MaintenanceOrder) -> dict:
    return {
        "id": str(order.id),
        "number": order.number,
        "asset": {"id": str(order.asset_id), "name": order.asset.name, "code": order.asset.code},
        "status": order.status,
        "status_display": order.get_status_display(),
        "priority": order.priority,
        "due_date": order.due_date.isoformat() if order.due_date else None,
        "due_state": getattr(order, "due_state", "no_prazo"),
        "assignee": order.assignee.display_name if order.assignee else None,
        "assignee_active": order.assignee.is_active if order.assignee else None,
    }


def execute_tool(name: str, arguments: dict | None, service_user, *, write_enabled: bool) -> dict:
    """Executa uma ferramenta MCP delegando às permissões do usuário de serviço."""

    arguments = arguments or {}
    if write_enabled is False and name in WRITE_TOOLS:
        raise PermissionDenied("As ferramentas de escrita do MCP estão desabilitadas.")
    handler = {
        "list_assets": _list_assets,
        "list_orders": _list_orders,
        "get_dashboard_summary": _dashboard,
        "create_request": _create_request,
        "update_order_status": _update_status,
    }.get(name)
    if handler is None:
        raise ValidationError({"detail": f"Ferramenta MCP desconhecida: {name}"})
    return handler(arguments, service_user)


def _limit(arguments: dict, default: int = 20) -> int:
    try:
        value = int(arguments.get("limit", default))
    except (TypeError, ValueError):
        value = default
    return min(max(value, 1), 100)


def _list_assets(arguments: dict, service_user) -> dict:  # noqa: ANN001
    _require(service_user, "inventory.view")
    qs = Asset.objects.select_related("plant_unit", "line", "department").filter(is_archived=False)
    query = (arguments.get("query") or "").strip()
    if query:
        qs = qs.filter(Q(name__icontains=query) | Q(code__icontains=query))
    assets = list(qs.order_by("path")[: _limit(arguments)])
    return {
        "count": len(assets),
        "assets": [
            {
                "id": str(asset.id),
                "name": asset.name,
                "code": asset.code,
                "path": asset.path,
                "depth": asset.depth,
                "operational_status": asset.operational_status,
                "hierarchy": asset.hierarchy_label,
                "plant_unit": asset.plant_unit.name,
                "line": asset.line.name,
            }
            for asset in assets
        ],
    }


def _list_orders(arguments: dict, service_user) -> dict:  # noqa: ANN001
    _require(service_user, "orders.view")
    status_param = arguments.get("status") or "solicitada,aberta,em_execucao"
    statuses = [value.strip() for value in status_param.split(",") if value.strip()]
    qs = MaintenanceOrder.objects.select_related("asset", "assignee").filter(status__in=statuses)
    if arguments.get("plant_unit"):
        qs = qs.filter(asset__plant_unit_id=arguments["plant_unit"])
    if arguments.get("assignee"):
        qs = qs.filter(assignee_id=arguments["assignee"])
    qs = with_due_state(qs).order_by("due_date", "number")
    orders = list(qs[: _limit(arguments)])
    return {"count": len(orders), "orders": [_order_payload(order) for order in orders]}


def _dashboard(arguments: dict, service_user) -> dict:  # noqa: ANN001
    _require(service_user, "dashboard.view")
    qs = MaintenanceOrder.objects.all()
    if arguments.get("plant_unit"):
        qs = qs.filter(asset__plant_unit_id=arguments["plant_unit"])
    if arguments.get("line"):
        qs = qs.filter(asset__line_id=arguments["line"])
    return dashboard_summary(qs)


def _create_request(arguments: dict, service_user) -> dict:  # noqa: ANN001
    _require(service_user, "orders.create")
    asset_id = arguments.get("asset_id")
    if not asset_id:
        raise ValidationError({"asset": "O ativo é obrigatório."})
    asset = Asset.objects.filter(pk=asset_id).first()
    if asset is None:
        raise ValidationError({"asset": "Ativo inexistente ou arquivado."})
    order = create_request(
        asset=asset,
        description=arguments.get("description", ""),
        priority=arguments.get("priority", MaintenanceOrder.Priority.MEDIA),
        user=service_user,
    )
    return {"order": _order_payload(order), "created": True}


def _update_status(arguments: dict, service_user) -> dict:  # noqa: ANN001
    _require(service_user, "orders.transition")
    order_id = arguments.get("order_id")
    order = MaintenanceOrder.objects.select_related("asset", "assignee").filter(pk=order_id).first()
    if order is None:
        raise ValidationError({"order": "Ordem inexistente."})
    target = arguments.get("status")
    if target not in MaintenanceOrder.Status.values:
        raise ValidationError({"status": "Situação inválida."})
    data: dict = {}
    due_date = arguments.get("due_date")
    if due_date:
        try:
            data["due_date"] = date.fromisoformat(str(due_date))
        except ValueError as exc:
            raise ValidationError({"due_date": "Data inválida."}) from exc
    for field in ("executed_service", "cancel_reason"):
        if arguments.get(field):
            data[field] = arguments[field]
    if arguments.get("hours_worked") is not None:
        data["hours_worked"] = arguments["hours_worked"]
    updated = transition(order, target, service_user, **data)
    return {"order": _order_payload(updated), "updated": True}


def serialize_tool_result(result: dict) -> str:
    return json.dumps(result, ensure_ascii=False, default=str)
