from __future__ import annotations

import pytest
from django.core.exceptions import ValidationError

from apps.inventory.models import Asset
from apps.inventory.services import move_asset
from apps.maintenance.models import MaintenanceOrder
from tests.factories import (
    AssetFactory,
    DepartmentFactory,
    OrderFactory,
    PlantUnitFactory,
    ProductionLineFactory,
)

pytestmark = pytest.mark.django_db


def hierarchy():
    unit = PlantUnitFactory()
    department = DepartmentFactory(plant_unit=unit)
    line = ProductionLineFactory(department=department)
    return unit, department, line


def make_asset(line, name="Ativo", code="PAT-1", parent=None):
    return Asset.objects.create(name=name, code=code, line=line, parent=parent)


def test_codigo_duplicado_por_nivel(api_client, admin):
    unit, department, line = hierarchy()
    client = api_client
    client.force_authenticate(admin)
    payload = {"name": "Linha A", "code": "L1", "department": str(department.id)}
    assert client.post("/api/v1/inventory/lines/", payload, format="json").status_code == 201
    duplicated = client.post("/api/v1/inventory/lines/", payload, format="json")
    assert duplicated.status_code == 400
    assert "código" in str(duplicated.json()).lower()


def test_departamento_em_unidade_inexistente(api_client, admin):
    client = api_client
    client.force_authenticate(admin)
    response = client.post(
        "/api/v1/inventory/departments/",
        {
            "name": "Inválido",
            "code": "D1",
            "plant_unit": "00000000-0000-0000-0000-000000000000",
        },
        format="json",
    )
    assert response.status_code == 400


def test_cinco_niveis_permitidos_e_sexto_rejeitado():
    _, _, line = hierarchy()
    parent = None
    for level in range(1, 6):
        parent = make_asset(line, name=f"Nível {level}", code=f"N{level}", parent=parent)
        assert parent.depth == level
    with pytest.raises(ValidationError):
        make_asset(line, name="Nível 6", code="N6", parent=parent)


def test_subativo_pela_api_herda_linha_do_pai(api_client, admin):
    unit, _, line = hierarchy()
    parent = make_asset(line, "Pai", "PAI")
    client = api_client
    client.force_authenticate(admin)
    response = client.post(
        "/api/v1/inventory/assets/",
        {"name": "Filho via API", "code": "FILHO-API", "parent": str(parent.id)},
        format="json",
    )
    assert response.status_code == 201, response.content
    body = response.json()
    assert body["depth"] == 2
    assert body["line"] == str(line.id)
    assert body["plant_unit"] == str(unit.id)


def test_codigo_patrimonio_unico_por_unidade():
    unit, department, line = hierarchy()
    make_asset(line, code="PAT-X")
    from django.db import IntegrityError

    with pytest.raises(IntegrityError):
        make_asset(line, name="Duplicado", code="PAT-X")
    unit2 = PlantUnitFactory()
    dept2 = DepartmentFactory(plant_unit=unit2)
    line2 = ProductionLineFactory(department=dept2)
    make_asset(line2, name="Outro", code="PAT-X")


def test_movimentacao_que_gera_ciclo_rejeitada():
    _, _, line = hierarchy()
    first = make_asset(line, "A", "A")
    second = make_asset(line, "B", "B", parent=first)
    with pytest.raises(ValidationError):
        move_asset(first, second, line)
    first.refresh_from_db()
    assert first.parent_id is None


def test_movimentacao_que_excede_cinco_niveis_rejeitada():
    _, _, line = hierarchy()
    chain = []
    parent = None
    for level in range(1, 6):
        parent = make_asset(line, f"T{level}", f"T{level}", parent=parent)
        chain.append(parent)
    other_root = make_asset(line, "Outro", "OUT")
    other_2 = make_asset(line, "Outro 2", "OUT2", parent=other_root)
    other_3 = make_asset(line, "Outro 3", "OUT3", parent=other_2)
    other_4 = make_asset(line, "Outro 4", "OUT4", parent=other_3)
    with pytest.raises(ValidationError):
        move_asset(chain[2], other_4, line)
    chain[2].refresh_from_db()
    assert chain[2].depth == 3


def test_path_dos_descendentes_recalculado_ao_mover():
    _, _, line = hierarchy()
    root = make_asset(line, "Raiz", "R")
    child = make_asset(line, "Filho", "F", parent=root)
    grandchild = make_asset(line, "Neto", "N", parent=child)
    target = make_asset(line, "Destino", "D")
    move_asset(child, target, line)
    child.refresh_from_db()
    grandchild.refresh_from_db()
    assert child.depth == 2
    assert grandchild.depth == 3
    assert grandchild.path.startswith(child.path)
    assert child.path.startswith(target.path)


def test_exclusao_protegida_por_filhos_e_ordens():
    unit, department, line = hierarchy()
    root = make_asset(line, "Raiz", "R")
    make_asset(line, "Filho", "F", parent=root)
    with pytest.raises(ValidationError):
        root.delete()
    with pytest.raises(ValidationError):
        line.delete()
    with pytest.raises(ValidationError):
        department.delete()

    order = OrderFactory(asset=root)
    with pytest.raises(ValidationError):
        unit.delete()
    assert MaintenanceOrder.objects.filter(pk=order.pk).exists()


def test_arquivamento_remove_das_listas_operacionais(api_client, admin):
    _, _, line = hierarchy()
    asset = make_asset(line, "Ativo Arquivável", "ARQ")
    client = api_client
    client.force_authenticate(admin)
    response = client.post(f"/api/v1/inventory/assets/{asset.id}/archive/")
    assert response.status_code == 200
    asset.refresh_from_db()
    assert asset.is_archived is True
    listed = client.get("/api/v1/inventory/assets/").json()
    assert all(str(item["id"]) != str(asset.id) for item in listed["results"])
    with_archived = client.get("/api/v1/inventory/assets/?include_archived=true").json()
    assert any(str(item["id"]) == str(asset.id) for item in with_archived["results"])
    autocomplete = client.get("/api/v1/inventory/assets/autocomplete/?q=Arquiv").json()
    assert autocomplete == []
    detail = client.get(f"/api/v1/inventory/assets/{asset.id}/")
    assert detail.status_code == 200


def test_agregacao_de_ordens_na_unidade_fabril(api_client, admin):
    unit, department, line = hierarchy()
    root = make_asset(line, "Raiz", "R")
    child = make_asset(line, "Filho", "F", parent=root)
    order = OrderFactory(asset=child, description="Falha no filho")
    client = api_client
    client.force_authenticate(admin)
    response = client.get(f"/api/v1/inventory/nodes/plant_unit/{unit.id}/")
    assert response.status_code == 200
    body = response.json()
    assert body["orders_count"] == 1
    assert body["orders"][0]["number"] == order.number
    assert body["orders"][0]["origin"]
    assert "Filho" in body["orders"][0]["origin"]


def test_no_sem_ordens_estado_vazio(api_client, admin):
    unit, _, _ = hierarchy()
    client = api_client
    client.force_authenticate(admin)
    body = client.get(f"/api/v1/inventory/nodes/plant_unit/{unit.id}/").json()
    assert body["orders"] == []
    assert body["empty"] is True
    assert body["empty_message"]


def test_autocomplete_minimo_tres_e_caminho(api_client, admin):
    unit, department, line = hierarchy()
    make_asset(line, "Compressor Principal", "COMP-01")
    client = api_client
    client.force_authenticate(admin)
    short = client.get("/api/v1/inventory/assets/autocomplete/?q=Co")
    assert short.status_code == 400
    found = client.get("/api/v1/inventory/assets/autocomplete/?q=Comp").json()
    assert len(found) == 1
    assert found[0]["hierarchy"]["plant_unit"]["id"] == str(unit.id)
    assert "Compressor" in found[0]["label"]
    empty = client.get("/api/v1/inventory/assets/autocomplete/?q=zzzz").json()
    assert empty == []
    line_result = client.get("/api/v1/inventory/lines/autocomplete/?q=Lin").json()
    assert len(line_result) == 1
    assert "label" in line_result[0]


def test_crud_e_paginacao(api_client, admin):
    unit, department, line = hierarchy()
    client = api_client
    client.force_authenticate(admin)
    response = client.post(
        "/api/v1/inventory/plant-units/",
        {"name": "Nova Unidade", "code": "NOV"},
        format="json",
    )
    assert response.status_code == 201
    created = response.json()
    assert created["name"] == "Nova Unidade"
    assert client.get("/api/v1/inventory/plant-units/").json()["count"] == 2
    patched = client.patch(
        f"/api/v1/inventory/plant-units/{created['id']}/",
        {"name": "Renomeada"},
        format="json",
    )
    assert patched.status_code == 200
    deleted = client.delete(f"/api/v1/inventory/plant-units/{created['id']}/")
    assert deleted.status_code == 204


def test_escrita_de_inventario_restrita_ao_perfil(api_client, operator, analyst):
    _, _, line = hierarchy()
    api_client.force_authenticate(operator)
    response = api_client.post(
        "/api/v1/inventory/assets/",
        {"name": "Sem permissão", "code": "SP", "line": str(line.id)},
        format="json",
    )
    assert response.status_code == 403

    api_client.force_authenticate(analyst)
    allowed = api_client.post(
        "/api/v1/inventory/assets/",
        {"name": "Permitido", "code": "OK", "line": str(line.id)},
        format="json",
    )
    assert allowed.status_code == 201


def test_tree_retorna_hierarquia(api_client, admin):
    unit, department, line = hierarchy()
    make_asset(line, "Ativo Árvore", "TREE")
    api_client.force_authenticate(admin)
    response = api_client.get("/api/v1/inventory/tree/")
    assert response.status_code == 200
    tree = response.json()["tree"]
    assert tree[0]["id"] == str(unit.id)
    assert tree[0]["departments"][0]["lines"][0]["assets"][0]["name"] == "Ativo Árvore"


def test_api_exige_autenticacao(api_client):
    assert api_client.get("/api/v1/inventory/plant-units/").status_code == 401


def test_dataset_factory_consistente():
    asset = AssetFactory()
    assert asset.depth == 1
    assert asset.path.startswith(f"/{asset.plant_unit_id}/{asset.line_id}/")
