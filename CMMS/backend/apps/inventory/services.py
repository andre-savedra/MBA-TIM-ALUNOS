from __future__ import annotations

from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import Max

from apps.inventory.models import Asset, Department, PlantUnit, ProductionLine

KIND_LABELS = {
    "plant_unit": "Unidade fabril",
    "department": "Departamento",
    "line": "Linha de produção",
    "asset": "Ativo",
}


def assert_node_deletable(kind: str, node) -> None:  # noqa: ANN001
    """Impede exclusão de nós com descendentes ou ordens vinculadas."""

    from apps.maintenance.models import MaintenanceOrder

    problems: list[str] = []
    if kind == "plant_unit":
        departments = node.departments.count()
        if departments:
            problems.append(f"{departments} departamento(s) vinculado(s)")
        if MaintenanceOrder.objects.filter(asset__plant_unit=node).exists():
            problems.append("ordens de manutenção vinculadas")
    elif kind == "department":
        lines = node.production_lines.count()
        if lines:
            problems.append(f"{lines} linha(s) de produção vinculada(s)")
        if node.assets.exists():
            problems.append(f"{node.assets.count()} ativo(s) vinculado(s)")
    elif kind == "line":
        assets = node.assets.count()
        if assets:
            problems.append(f"{assets} ativo(s) vinculado(s)")
        if MaintenanceOrder.objects.filter(asset__line=node).exists():
            problems.append("ordens de manutenção vinculadas")
    elif kind == "asset":
        children = node.children.count()
        if children:
            problems.append(f"{children} subativo(s) vinculado(s)")
        if MaintenanceOrder.objects.filter(asset=node).exists():
            problems.append("ordens de manutenção vinculadas")
    if problems:
        raise ValidationError(
            f"Não é possível excluir este nó: {'; '.join(problems)}. "
            "Use o arquivamento para preservar o histórico."
        )


@transaction.atomic
def archive_node(kind: str, node, archived: bool = True) -> None:  # noqa: ANN001
    """Arquiva (ou restaura) um nó e seus descendentes, preservando histórico."""

    if kind == "plant_unit":
        node.departments.update(is_archived=archived)
        ProductionLine.objects.filter(department__plant_unit=node).update(is_archived=archived)
        Asset.objects.filter(plant_unit=node).update(is_archived=archived)
    elif kind == "department":
        ProductionLine.objects.filter(department=node).update(is_archived=archived)
        Asset.objects.filter(department=node).update(is_archived=archived)
    elif kind == "line":
        Asset.objects.filter(line=node).update(is_archived=archived)
    elif kind == "asset":
        Asset.objects.filter(path__startswith=node.path).update(is_archived=archived)
    node.is_archived = archived
    node.save(update_fields=["is_archived"])


@transaction.atomic
def move_asset(asset: Asset, parent: Asset | None, line: ProductionLine | None) -> Asset:
    """Move um ativo validando ciclo, profundidade e coerência de linha."""

    if parent is not None:
        if parent.pk == asset.pk:
            raise ValidationError("Um ativo não pode ser movido para dentro de si mesmo.")
        if parent.path.startswith(asset.path):
            raise ValidationError("Movimentação inválida: ciclo na hierarquia de ativos.")
        if parent.is_archived:
            raise ValidationError("O ativo de destino está arquivado.")
    asset.parent = parent
    if parent is None:
        if line is None:
            line = asset.line
        asset.line = line
    asset.save()
    return asset


def subtree_height(asset: Asset) -> int:
    current = asset.depth
    deepest = Asset.objects.filter(path__startswith=asset.path).aggregate(m=Max("depth"))["m"]
    return (deepest or current) - current


def node_orders(kind: str, node):
    """Ordens diretamente vinculadas (ativo) ou agregadas (nós pais)."""

    from apps.maintenance.models import MaintenanceOrder

    qs = MaintenanceOrder.objects.select_related(
        "asset", "asset__plant_unit", "asset__line", "asset__department", "assignee"
    )
    if kind == "plant_unit":
        return qs.filter(asset__plant_unit=node)
    if kind == "department":
        return qs.filter(asset__department=node)
    if kind == "line":
        return qs.filter(asset__line=node)
    if kind == "asset":
        return qs.filter(asset__path__startswith=node.path)
    raise ValidationError("Tipo de nó inválido.")


def get_node(kind: str, pk: str):  # noqa: ANN201
    mapping = {
        "plant-unit": (PlantUnit, "plant_unit"),
        "plant_unit": (PlantUnit, "plant_unit"),
        "department": (Department, "department"),
        "line": (ProductionLine, "line"),
        "asset": (Asset, "asset"),
    }
    entry = mapping.get(kind)
    if entry is None:
        raise ValidationError("Tipo de nó inválido.")
    model, normalized = entry
    obj = model.objects.filter(pk=pk).first()
    if obj is None:
        raise ValidationError("Nó de inventário não encontrado.")
    return normalized, obj


def build_tree(include_archived: bool = False) -> list[dict]:
    """Monta a árvore completa em memória com três consultas."""

    units_qs = PlantUnit.objects.all()
    departments_qs = Department.objects.all()
    lines_qs = ProductionLine.objects.all()
    assets_qs = Asset.objects.all()
    if not include_archived:
        units_qs = units_qs.filter(is_archived=False)
        departments_qs = departments_qs.filter(is_archived=False)
        lines_qs = lines_qs.filter(is_archived=False)
        assets_qs = assets_qs.filter(is_archived=False)

    assets_by_parent: dict = {}
    for asset in assets_qs.order_by("path"):
        assets_by_parent.setdefault(asset.parent_id, []).append(asset)

    def asset_node(asset: Asset) -> dict:
        return {
            "id": str(asset.id),
            "kind": "asset",
            "name": asset.name,
            "code": asset.code,
            "asset_type": asset.asset_type,
            "operational_status": asset.operational_status,
            "depth": asset.depth,
            "path": asset.path,
            "children": [asset_node(child) for child in assets_by_parent.get(asset.id, [])],
        }

    lines_by_department: dict = {}
    for line in lines_qs.order_by("name"):
        lines_by_department.setdefault(line.department_id, []).append(line)

    departments_by_unit: dict = {}
    for dept in departments_qs.order_by("name"):
        departments_by_unit.setdefault(dept.plant_unit_id, []).append(dept)

    tree = []
    for unit in units_qs.order_by("name"):
        unit_data = {
            "id": str(unit.id),
            "kind": "plant_unit",
            "name": unit.name,
            "code": unit.code,
            "departments": [],
        }
        for dept in departments_by_unit.get(unit.id, []):
            dept_data = {
                "id": str(dept.id),
                "kind": "department",
                "name": dept.name,
                "code": dept.code,
                "lines": [],
            }
            for line in lines_by_department.get(dept.id, []):
                line_data = {
                    "id": str(line.id),
                    "kind": "line",
                    "name": line.name,
                    "code": line.code,
                    "assets": [
                        asset_node(a)
                        for a in assets_by_parent.get(None, [])
                        if a.line_id == line.id
                    ],
                }
                dept_data["lines"].append(line_data)
            unit_data["departments"].append(dept_data)
        tree.append(unit_data)
    return tree


def asset_hierarchy_payload(asset: Asset) -> dict:
    return {
        "asset": {"id": str(asset.id), "name": asset.name, "code": asset.code},
        "plant_unit": {
            "id": str(asset.plant_unit_id),
            "name": asset.plant_unit.name,
            "code": asset.plant_unit.code,
        },
        "department": {
            "id": str(asset.department_id),
            "name": asset.department.name,
        },
        "line": {"id": str(asset.line_id), "name": asset.line.name, "code": asset.line.code},
        "path": asset.path,
        "label": asset.hierarchy_label,
        "depth": asset.depth,
    }
