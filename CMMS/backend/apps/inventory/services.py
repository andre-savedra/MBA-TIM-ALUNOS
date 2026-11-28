"""Regras de negócio do inventário: unicidade, movimentação e agregação."""

from __future__ import annotations

from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import Q

from apps.inventory.models import Asset, Department, PlantUnit, ProductionLine


def asset_code_conflicts(code: str, line: ProductionLine, exclude_pk=None) -> bool:
    """Código de patrimônio é único por unidade fabril (não por linha)."""
    unit = line.department.plant_unit
    queryset = Asset.objects.filter(
        code__iexact=code, line__department__plant_unit=unit
    )
    if exclude_pk:
        queryset = queryset.exclude(pk=exclude_pk)
    return queryset.exists()


def subtree_height(asset: Asset) -> int:
    """Altura da subárvore abaixo do ativo (0 quando não há subativos)."""
    children = list(asset.children.all())
    if not children:
        return 0
    return 1 + max(subtree_height(child) for child in children)


@transaction.atomic
def move_asset(asset: Asset, *, parent: Asset | None = None, line: ProductionLine | None = None) -> Asset:
    """Move um ativo (e sua subárvore) validando ciclo e limite de níveis."""
    new_line = line or asset.line
    new_parent = parent

    if new_parent is not None:
        if new_parent.pk == asset.pk:
            raise ValidationError("Um ativo não pode ser movido para dentro de si mesmo.")
        if new_parent.path.startswith(asset.path):
            raise ValidationError("Não é possível mover um ativo para dentro de seu descendente.")
        if new_parent.line_id != new_line.pk:
            raise ValidationError("O ativo destino pertence a outra linha de produção.")

    new_depth = (new_parent.depth + 1) if new_parent else 1
    deepest = new_depth + subtree_height(asset)
    if deepest > asset.max_depth:
        raise ValidationError(
            f"A movimentação excede o limite de {asset.max_depth} níveis de aninhamento."
        )

    asset.parent = new_parent
    asset.line = new_line
    asset.depth, asset.path = asset.compute_depth_and_path()
    asset.save(update_fields=["parent", "line", "depth", "path", "updated_at"])

    _refresh_descendants(asset)
    return asset


def _refresh_descendants(asset: Asset) -> None:
    for child in asset.children.all():
        child.depth, child.path = child.compute_depth_and_path()
        child.save(update_fields=["depth", "path", "updated_at"])
        _refresh_descendants(child)


def open_orders_queryset(asset: Asset):
    from apps.maintenance.models import MaintenanceOrder, OrderStatus

    return MaintenanceOrder.objects.filter(asset=asset).exclude(
        status__in=[OrderStatus.CLOSED, OrderStatus.CANCELLED]
    )


@transaction.atomic
def archive_asset(asset: Asset) -> Asset:
    if asset.children.exists():
        raise ValidationError("Arquive ou mova os subativos antes de arquivar este ativo.")
    if open_orders_queryset(asset).exists():
        raise ValidationError("Existem ordens de manutenção abertas para este ativo.")
    asset.is_archived = True
    asset.save(update_fields=["is_archived", "updated_at"])
    return asset


@transaction.atomic
def unarchive_asset(asset: Asset) -> Asset:
    asset.is_archived = False
    asset.save(update_fields=["is_archived", "updated_at"])
    return asset


def delete_node(node) -> None:
    """Exclusão protegida para qualquer nó da hierarquia."""
    if isinstance(node, PlantUnit):
        if node.departments.exists():
            raise ValidationError("A unidade fabril possui departamentos vinculados.")
    elif isinstance(node, Department):
        if node.lines.exists():
            raise ValidationError("O departamento possui linhas de produção vinculadas.")
    elif isinstance(node, ProductionLine):
        if node.assets.exists():
            raise ValidationError("A linha possui ativos vinculados.")
    node.delete()


def assets_in_subtree(asset: Asset):
    return Asset.objects.filter(path__startswith=asset.path)


def orders_for_node(node_type: str, node):
    """Ordens vinculadas ao nó, agregando descendentes quando houver."""
    from apps.maintenance.models import MaintenanceOrder

    queryset = MaintenanceOrder.objects.select_related(
        "asset", "asset__line", "asset__line__department", "assignee"
    )
    if node_type == "plant_unit":
        return queryset.filter(asset__line__department__plant_unit=node)
    if node_type == "department":
        return queryset.filter(asset__line__department=node)
    if node_type == "line":
        return queryset.filter(asset__line=node)
    if node_type == "asset":
        return queryset.filter(Q(asset=node) | Q(asset__path__startswith=node.path))
    raise ValidationError("Tipo de nó inválido.")


def resolve_node(node_type: str, node_id):
    mapping = {
        "plant_unit": PlantUnit,
        "department": Department,
        "line": ProductionLine,
        "asset": Asset,
    }
    model = mapping.get(node_type)
    if model is None:
        raise ValidationError("Tipo de nó inválido.")
    return model.objects.get(pk=node_id)
