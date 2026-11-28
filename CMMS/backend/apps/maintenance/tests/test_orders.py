"""Testes das ordens de manutenção, prazos, histórico e export CSV."""

from __future__ import annotations

from datetime import timedelta

import pytest
from django.core.exceptions import ValidationError
from django.utils import timezone

from apps.maintenance.models import MaintenanceOrder, OrderEvent, OrderStatus

pytestmark = pytest.mark.django_db


def create_order(client, asset, **overrides):
    payload = {
        "asset": str(asset.id),
        "title": "Troca de correia",
        "description": "Correia desgastada na esteira",
        "priority": "media",
    }
    payload.update(overrides)
    return client.post("/api/v1/orders/", payload)


def open_order(client, asset, days=3, **overrides):
    due = timezone.localdate() + timedelta(days=days)
    overrides.setdefault("due_date", due.isoformat())
    response = create_order(client, asset, **overrides)
    assert response.status_code == 201, response.data
    return response.data


def test_operator_creates_request(operator_client, plant):
    response = create_order(operator_client, plant["asset"])
    assert response.status_code == 201
    assert response.data["status"] == OrderStatus.REQUESTED
    assert response.data["number"].startswith("OM-")
    assert response.data["due_date"] is None


def test_number_is_sequential_and_unique(operator_client, plant):
    first = create_order(operator_client, plant["asset"]).data
    second = create_order(operator_client, plant["asset"]).data
    assert first["number"] != second["number"]
    assert MaintenanceOrder.objects.count() == 2


def test_analyst_can_open_order_with_due_date(analyst_client, plant):
    data = open_order(analyst_client, plant["asset"], days=10)
    assert data["status"] == OrderStatus.OPEN
    assert data["due_date"] == (timezone.localdate() + timedelta(days=10)).isoformat()


def test_cannot_create_order_for_archived_asset(operator_client, plant):
    plant["asset"].is_archived = True
    plant["asset"].save(update_fields=["is_archived"])
    response = create_order(operator_client, plant["asset"])
    assert response.status_code == 400


def test_approve_requires_analyst(operator_client, analyst_client, plant):
    order = create_order(operator_client, plant["asset"]).data
    assert operator_client.post(f"/api/v1/orders/{order['id']}/approve/", {}).status_code == 403

    approved = analyst_client.post(
        f"/api/v1/orders/{order['id']}/approve/", {"priority": "alta"}
    )
    assert approved.status_code == 200
    assert approved.data["status"] == OrderStatus.OPEN
    assert approved.data["priority"] == "alta"
    assert approved.data["due_date"] is not None


def test_invalid_transition_is_rejected(analyst_client, plant):
    order = open_order(analyst_client, plant["asset"])
    closed = analyst_client.post(
        f"/api/v1/orders/{order['id']}/close/",
        {"executed_service": "Serviço concluído", "hours_worked": "2.5"},
    )
    assert closed.status_code == 200
    assert closed.data["status"] == OrderStatus.CLOSED

    invalid = analyst_client.post(f"/api/v1/orders/{order['id']}/start/", {})
    assert invalid.status_code == 400
    assert "inválida" in str(invalid.data).lower() or "invalida" in str(invalid.data).lower()


def test_start_requires_assignee_or_analyst(
    analyst_client, maintenance_client, maintenance_user, plant
):
    order = open_order(analyst_client, plant["asset"])
    assert (
        analyst_client.post(
            f"/api/v1/orders/{order['id']}/assign/", {"assignee": maintenance_user.id}
        ).status_code
        == 200
    )

    started = maintenance_client.post(f"/api/v1/orders/{order['id']}/start/", {})
    assert started.status_code == 200
    assert started.data["status"] == OrderStatus.IN_PROGRESS
    assert started.data["started_at"] is not None


def test_close_requires_executed_service(analyst_client, plant):
    order = open_order(analyst_client, plant["asset"])
    response = analyst_client.post(f"/api/v1/orders/{order['id']}/close/", {})
    assert response.status_code == 400
    assert "executed_service" in str(response.data)


def test_close_after_due_date_is_flagged(analyst_client, plant):
    order = open_order(analyst_client, plant["asset"], days=-2)
    response = analyst_client.post(
        f"/api/v1/orders/{order['id']}/close/",
        {"executed_service": "Correia substituída", "hours_worked": "1.0"},
    )
    assert response.status_code == 200
    assert response.data["closed_late"] is True
    assert response.data["closed_at"] is not None


def test_cancel_requires_reason(analyst_client, plant):
    order = open_order(analyst_client, plant["asset"])
    assert analyst_client.post(f"/api/v1/orders/{order['id']}/cancel/", {}).status_code == 400

    response = analyst_client.post(
        f"/api/v1/orders/{order['id']}/cancel/", {"reason": "Equipamento desativado"}
    )
    assert response.status_code == 200
    assert response.data["status"] == OrderStatus.CANCELLED
    assert response.data["cancellation_reason"] == "Equipamento desativado"


def test_reopen_closed_order(analyst_client, plant):
    order = open_order(analyst_client, plant["asset"], days=3)
    analyst_client.post(
        f"/api/v1/orders/{order['id']}/close/",
        {"executed_service": "Serviço", "hours_worked": "1"},
    )
    response = analyst_client.post(f"/api/v1/orders/{order['id']}/reopen/", {})
    assert response.status_code == 200
    assert response.data["status"] == OrderStatus.OPEN
    assert response.data["closed_at"] is None


def test_deadline_classification_borders(analyst_client, plant):
    today = timezone.localdate()
    overdue = open_order(analyst_client, plant["asset"], days=-1, title="Atrasada")
    four = open_order(analyst_client, plant["asset"], days=4, title="Quatro dias")
    five = open_order(analyst_client, plant["asset"], days=5, title="Cinco dias")
    six = open_order(analyst_client, plant["asset"], days=6, title="Seis dias")

    response = analyst_client.get("/api/v1/orders/?page_size=50")
    states = {item["id"]: item["deadline_state"] for item in response.data["results"]}

    assert states[overdue["id"]] == "atrasada"
    assert states[four["id"]] == "vencendo"
    assert states[five["id"]] == "vencendo"
    assert states[six["id"]] == "no_prazo"
    assert MaintenanceOrder.objects.filter(due_date__lt=today).count() == 1


def test_deadline_states_do_not_include_closed_orders(analyst_client, plant):
    order = open_order(analyst_client, plant["asset"])
    analyst_client.post(
        f"/api/v1/orders/{order['id']}/close/", {"executed_service": "Feito", "hours_worked": "1"}
    )
    response = analyst_client.get("/api/v1/orders/")
    states = {item["id"]: item["deadline_state"] for item in response.data["results"]}
    assert states[order["id"]] == "fechada"


def test_history_is_appended_and_immutable(analyst_client, plant):
    order = open_order(analyst_client, plant["asset"])
    analyst_client.post(f"/api/v1/orders/{order['id']}/start/", {})
    analyst_client.post(
        f"/api/v1/orders/{order['id']}/close/", {"executed_service": "Feito", "hours_worked": "1"}
    )

    events = OrderEvent.objects.filter(order_id=order["id"]).order_by("created_at")
    types = list(events.values_list("event_type", flat=True))
    assert types[0] == "created"
    assert types.count("status_changed") == 2  # início e encerramento

    event = events.first()
    event.message = "alterado"
    with pytest.raises(ValidationError):
        event.save()

    with pytest.raises(ValidationError):
        event.delete()


def test_deactivated_assignee_leaves_order_without_owner(
    admin_client, analyst_client, maintenance_user, plant
):
    order = open_order(analyst_client, plant["asset"])
    analyst_client.post(f"/api/v1/orders/{order['id']}/assign/", {"assignee": maintenance_user.id})

    assert admin_client.delete(f"/api/v1/users/{maintenance_user.id}/").status_code == 204

    response = analyst_client.get(f"/api/v1/orders/{order['id']}/")
    assert response.data["assignee"] is None
    assert response.data["assignee_name"] is None


def test_filters_combine(analyst_client, plant):
    open_order(analyst_client, plant["asset"], days=3, title="Correia")
    open_order(analyst_client, plant["asset"], days=30, title="Motor", priority="alta")

    response = analyst_client.get(
        f"/api/v1/orders/?plant_unit={plant['unit'].id}&status=aberta&priority=alta"
    )
    assert response.data["count"] == 1
    assert response.data["results"][0]["title"] == "Motor"

    by_line = analyst_client.get(f"/api/v1/orders/?line={plant['line'].id}")
    assert by_line.data["count"] == 2

    by_asset = analyst_client.get(f"/api/v1/orders/?asset={plant['asset'].id}")
    assert by_asset.data["count"] == 2

    search = analyst_client.get("/api/v1/orders/?search=Motor")
    assert search.data["count"] == 1

    empty = analyst_client.get("/api/v1/orders/?search=inexistente")
    assert empty.data["count"] == 0


def test_filter_by_assignee_me(analyst_client, maintenance_client, maintenance_user, plant):
    order = open_order(analyst_client, plant["asset"])
    analyst_client.post(f"/api/v1/orders/{order['id']}/assign/", {"assignee": maintenance_user.id})

    response = maintenance_client.get("/api/v1/orders/?assignee=me")
    assert response.data["count"] == 1

    unassigned = analyst_client.get("/api/v1/orders/?assignee=none")
    assert unassigned.data["count"] == 0


def test_summary_matches_count(analyst_client, plant):
    open_order(analyst_client, plant["asset"], days=-1)
    open_order(analyst_client, plant["asset"], days=4)
    open_order(analyst_client, plant["asset"], days=30)

    response = analyst_client.get("/api/v1/orders/")
    summary = response.data["summary"]
    assert summary["total"] == response.data["count"] == 3
    assert summary["open"] == 3
    assert summary["overdue"] == 1
    assert summary["due_soon"] == 1


def test_ordering_by_due_date(analyst_client, plant):
    late = open_order(analyst_client, plant["asset"], days=30, title="Depois")
    soon = open_order(analyst_client, plant["asset"], days=1, title="Antes")

    response = analyst_client.get("/api/v1/orders/?ordering=due_date")
    ids = [item["id"] for item in response.data["results"]]
    assert ids.index(soon["id"]) < ids.index(late["id"])


def test_export_csv_contains_all_filtered_rows(analyst_client, plant):
    for index in range(3):
        open_order(analyst_client, plant["asset"], days=index + 1, title=f"Ordem {index}")

    response = analyst_client.get("/api/v1/orders/export/?page_size=1")
    assert response.status_code == 200
    assert response["Content-Type"].startswith("text/csv")

    content = b"".join(response.streaming_content).decode("utf-8")
    assert content.startswith("\ufeff")
    assert "Número" in content
    assert "Ativo" in content
    assert content.count("OM-") == 3

    page = analyst_client.get("/api/v1/orders/?page_size=1")
    assert page.data["count"] == 3


def test_export_without_results_returns_404(analyst_client):
    response = analyst_client.get("/api/v1/orders/export/?search=nenhuma")
    assert response.status_code == 404
    assert "Nenhuma ordem" in str(response.data)


def test_export_respects_filters(analyst_client, plant):
    open_order(analyst_client, plant["asset"], days=2, title="Alvo", priority="alta")
    open_order(analyst_client, plant["asset"], days=2, title="Fora", priority="baixa")

    response = analyst_client.get("/api/v1/orders/export/?priority=alta")
    content = b"".join(response.streaming_content).decode("utf-8")
    lines = [line for line in content.splitlines() if line.strip()]
    assert len(lines) == 2  # cabeçalho + uma ordem
    assert "Alta" in content
    assert "Baixa" not in content
