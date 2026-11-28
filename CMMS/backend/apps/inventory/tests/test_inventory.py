"""Testes do inventário: hierarquia, limites, exclusão e agregação."""

from __future__ import annotations

import pytest

pytestmark = pytest.mark.django_db


def make_line(client, unit_name="Unidade B", code="UB"):
    unit = client.post("/api/v1/inventory/plant-units/", {"name": unit_name, "code": code})
    assert unit.status_code == 201, unit.data
    department = client.post(
        "/api/v1/inventory/departments/",
        {"plant_unit": unit.data["id"], "name": "Depto B", "code": "DB"},
    )
    assert department.status_code == 201, department.data
    line = client.post(
        "/api/v1/inventory/lines/",
        {"department": department.data["id"], "name": "Linha B", "code": "LB"},
    )
    assert line.status_code == 201, line.data
    return unit.data, department.data, line.data


def create_asset(client, line_id, name, code, parent=None):
    payload = {"line": line_id, "name": name, "code": code, "status": "operando"}
    if parent:
        payload["parent"] = str(parent)
    return client.post("/api/v1/inventory/assets/", payload)


def test_duplicate_codes_are_rejected(analyst_client):
    unit = analyst_client.post(
        "/api/v1/inventory/plant-units/", {"name": "Unidade C", "code": "UC"}
    )
    assert unit.status_code == 201
    duplicate = analyst_client.post(
        "/api/v1/inventory/plant-units/", {"name": "Outra", "code": "uc"}
    )
    assert duplicate.status_code == 400
    assert "code" in duplicate.data


def test_department_requires_existing_unit(analyst_client):
    response = analyst_client.post(
        "/api/v1/inventory/departments/",
        {
            "plant_unit": "00000000-0000-0000-0000-000000000000",
            "name": "Depto",
            "code": "D1",
        },
    )
    assert response.status_code == 400


def test_five_levels_allowed_and_sixth_rejected(analyst_client):
    _, _, line = make_line(analyst_client)
    parent = None
    for level in range(1, 6):
        response = create_asset(analyst_client, line["id"], f"Ativo nível {level}", f"NV-{level}", parent)
        assert response.status_code == 201, response.data
        assert response.data["depth"] == level
        parent = response.data["id"]

    sixth = create_asset(analyst_client, line["id"], "Ativo nível 6", "NV-6", parent)
    assert sixth.status_code == 400
    assert "limite" in str(sixth.data).lower()


def test_duplicate_asset_code_in_same_unit_is_rejected(analyst_client):
    _, department, line = make_line(analyst_client)
    other_line = analyst_client.post(
        "/api/v1/inventory/lines/", {"department": department["id"], "name": "Linha C", "code": "LC"}
    )
    assert other_line.status_code == 201

    assert create_asset(analyst_client, line["id"], "Bomba", "BOM-1").status_code == 201
    duplicate = create_asset(analyst_client, other_line.data["id"], "Bomba 2", "BOM-1")
    assert duplicate.status_code == 400
    assert "unidade fabril" in str(duplicate.data).lower()


def test_move_into_descendant_is_rejected(analyst_client):
    _, _, line = make_line(analyst_client)
    parent = create_asset(analyst_client, line["id"], "Pai", "P-1").data
    child = create_asset(analyst_client, line["id"], "Filho", "F-1", parent["id"]).data

    response = analyst_client.post(
        f"/api/v1/inventory/assets/{parent['id']}/move/", {"parent": child["id"]}
    )
    assert response.status_code == 400
    assert "descendente" in str(response.data).lower()


def test_move_that_exceeds_depth_is_rejected(analyst_client):
    _, _, line = make_line(analyst_client)
    a = create_asset(analyst_client, line["id"], "A", "A-1").data
    b = create_asset(analyst_client, line["id"], "B", "B-1", a["id"]).data
    create_asset(analyst_client, line["id"], "C", "C-1", b["id"])

    d = create_asset(analyst_client, line["id"], "D", "D-1").data
    e = create_asset(analyst_client, line["id"], "E", "E-1", d["id"]).data
    deep = create_asset(analyst_client, line["id"], "F", "F-1", e["id"]).data
    deepest = create_asset(analyst_client, line["id"], "G", "G-1", deep["id"]).data

    response = analyst_client.post(
        f"/api/v1/inventory/assets/{a['id']}/move/", {"parent": deepest["id"]}
    )
    assert response.status_code == 400
    assert "limite" in str(response.data).lower()


def test_deleting_nodes_with_children_is_blocked(analyst_client, plant):
    response = analyst_client.delete(f"/api/v1/inventory/plant-units/{plant['unit'].id}/")
    assert response.status_code == 400

    response = analyst_client.delete(f"/api/v1/inventory/lines/{plant['line'].id}/")
    assert response.status_code == 400

    child = create_asset(analyst_client, plant["line"].id, "Filho", "FIL-1", plant["asset"].id)
    assert child.status_code == 201
    response = analyst_client.delete(f"/api/v1/inventory/assets/{plant['asset'].id}/")
    assert response.status_code == 400


def test_archive_asset_with_open_order_is_blocked(analyst_client, maintenance_client, plant):
    created = analyst_client.post(
        "/api/v1/orders/",
        {
            "asset": str(plant["asset"].id),
            "title": "Ordem aberta",
            "description": "Teste",
            "priority": "media",
        },
    )
    assert created.status_code == 201

    response = analyst_client.post(f"/api/v1/inventory/assets/{plant['asset'].id}/archive/")
    assert response.status_code == 400
    assert "ordens" in str(response.data).lower()


def test_archive_asset_without_pending_issues(analyst_client, plant):
    response = analyst_client.post(f"/api/v1/inventory/assets/{plant['asset'].id}/archive/")
    assert response.status_code == 200
    assert response.data["is_archived"] is True

    listing = analyst_client.get("/api/v1/inventory/assets/")
    assert all(item["id"] != str(plant["asset"].id) for item in listing.data["results"])

    archived = analyst_client.get("/api/v1/inventory/assets/?is_archived=true")
    assert any(item["id"] == str(plant["asset"].id) for item in archived.data["results"])


def test_autocomplete_requires_three_characters(analyst_client, plant):
    short = analyst_client.get("/api/v1/inventory/assets/autocomplete/?q=At")
    assert short.status_code == 200
    assert short.data == []

    found = analyst_client.get("/api/v1/inventory/assets/autocomplete/?q=Ativ")
    assert found.status_code == 200
    assert found.data[0]["code"] == "AT-001"
    assert "Unidade Fabril A" in found.data[0]["path_names"]

    nothing = analyst_client.get("/api/v1/inventory/assets/autocomplete/?q=zzzz")
    assert nothing.data == []


def test_lines_autocomplete(analyst_client, plant):
    response = analyst_client.get("/api/v1/inventory/lines/autocomplete/?q=Lin")
    assert response.status_code == 200
    assert response.data[0]["name"] == "Linha A"
    assert response.data[0]["plant_unit_name"] == "Unidade Fabril A"


def test_inventory_tree_structure(analyst_client, plant):
    child = create_asset(analyst_client, plant["line"].id, "Subativo", "SUB-1", plant["asset"].id)
    assert child.status_code == 201

    response = analyst_client.get("/api/v1/inventory/tree/")
    assert response.status_code == 200
    unit_node = response.data[0]
    assert unit_node["type"] == "plant_unit"
    line_node = unit_node["departments"][0]["lines"][0]
    assert line_node["type"] == "line"
    root_asset = line_node["assets"][0]
    assert root_asset["code"] == "AT-001"
    assert root_asset["children"][0]["code"] == "SUB-1"


def test_node_orders_aggregate_descendants(analyst_client, plant):
    child = create_asset(analyst_client, plant["line"].id, "Subativo", "SUB-2", plant["asset"].id)
    assert child.status_code == 201

    for asset_id in (plant["asset"].id, child.data["id"]):
        assert (
            analyst_client.post(
                "/api/v1/orders/",
                {
                    "asset": str(asset_id),
                    "title": "Ordem",
                    "description": "Teste de agregação",
                    "priority": "baixa",
                },
            ).status_code
            == 201
        )

    by_unit = analyst_client.get(
        f"/api/v1/inventory/tree/plant_unit/{plant['unit'].id}/orders/"
    )
    assert by_unit.status_code == 200
    assert by_unit.data["count"] == 2
    assert by_unit.data["node"]["type"] == "plant_unit"

    by_asset = analyst_client.get(
        f"/api/v1/inventory/tree/asset/{plant['asset'].id}/orders/"
    )
    assert by_asset.data["count"] == 2

    no_orders = analyst_client.get(
        f"/api/v1/inventory/tree/department/{plant['department'].id}/orders/"
    )
    assert no_orders.data["count"] == 2


def test_node_without_orders_returns_empty_list(analyst_client, plant):
    response = analyst_client.get(
        f"/api/v1/inventory/tree/line/{plant['line'].id}/orders/"
    )
    assert response.status_code == 200
    assert response.data["results"] == []
    assert response.data["count"] == 0


def test_operator_cannot_write_inventory(operator_client, plant):
    response = operator_client.post(
        "/api/v1/inventory/plant-units/", {"name": "Nova", "code": "NV"}
    )
    assert response.status_code == 403

    assert operator_client.delete(f"/api/v1/inventory/assets/{plant['asset'].id}/").status_code == 403


def test_asset_serializer_exposes_full_path(analyst_client, plant):
    listing = analyst_client.get(f"/api/v1/inventory/assets/?line={plant['line'].id}")
    item = listing.data["results"][0]
    assert "Unidade Fabril A" in item["full_path"]
    assert item["plant_unit_name"] == "Unidade Fabril A"


def test_upload_and_remove_asset_photo(analyst_client, plant):
    import base64

    from django.core.files.uploadedfile import SimpleUploadedFile

    png = base64.b64decode(
        "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg=="
    )
    upload = SimpleUploadedFile("foto.png", png, content_type="image/png")

    response = analyst_client.post(
        f"/api/v1/inventory/assets/{plant['asset'].id}/photo/",
        {"photo": upload},
        format="multipart",
    )
    assert response.status_code == 200, response.data
    assert response.data["has_photo"] is True
    assert "/media/" in response.data["photo_url"]

    detail = analyst_client.get(f"/api/v1/inventory/assets/{plant['asset'].id}/")
    assert detail.data["has_photo"] is True

    removed = analyst_client.delete(f"/api/v1/inventory/assets/{plant['asset'].id}/photo/")
    assert removed.status_code == 204
    after = analyst_client.get(f"/api/v1/inventory/assets/{plant['asset'].id}/")
    assert after.data["has_photo"] is False


def test_reject_non_image_upload(analyst_client, plant):
    from django.core.files.uploadedfile import SimpleUploadedFile

    upload = SimpleUploadedFile("arquivo.txt", b"conteudo", content_type="text/plain")
    response = analyst_client.post(
        f"/api/v1/inventory/assets/{plant['asset'].id}/photo/",
        {"photo": upload},
        format="multipart",
    )
    assert response.status_code == 400
    assert "imagem" in str(response.data).lower()


def test_photo_upload_requires_manage_permission(operator_client, plant):
    from django.core.files.uploadedfile import SimpleUploadedFile

    upload = SimpleUploadedFile("foto.png", b"x", content_type="image/png")
    response = operator_client.post(
        f"/api/v1/inventory/assets/{plant['asset'].id}/photo/",
        {"photo": upload},
        format="multipart",
    )
    assert response.status_code == 403
