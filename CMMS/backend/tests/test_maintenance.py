from __future__ import annotations

from datetime import timedelta

import pytest
from django.core.exceptions import ValidationError
from django.utils import timezone

from apps.maintenance.models import MaintenanceOrder, OrderEvent
from apps.maintenance.services import ALLOWED_TRANSITIONS, create_request, transition
from tests.factories import (
    AssetFactory,
    MaintenanceFactory,
)

pytestmark = pytest.mark.django_db
BASE = "/api/v1/orders/"


def open_order(*, asset=None, due_days=5, assignee=None, status=MaintenanceOrder.Status.ABERTA):
    asset = asset or AssetFactory()
    return MaintenanceOrder.objects.create(
        asset=asset,
        description="Troca de rolamento",
        priority=MaintenanceOrder.Priority.ALTA,
        due_date=timezone.localdate() + timedelta(days=due_days),
        status=status,
        assignee=assignee,
    )


def test_numero_sequencial_unico_e_evento_de_criacao(operator):
    asset = AssetFactory()
    first = create_request(asset=asset, description="Primeira", priority="media", user=operator)
    second = create_request(asset=asset, description="Segunda", priority="media", user=operator)
    assert second.number == first.number + 1
    assert first.events.count() == 1
    event = first.events.first()
    assert event.event_type == OrderEvent.Type.CREATED
    assert event.actor == operator
    assert event.to_status == "solicitada"


def test_operador_abre_solicitacao_pela_api(auth_client, operator):
    asset = AssetFactory()
    response = auth_client(operator).post(
        BASE,
        {"asset": str(asset.id), "description": "Fumaça no painel", "priority": "alta"},
        format="json",
    )
    assert response.status_code == 201, response.content
    body = response.json()
    assert body["status"] == "solicitada"
    assert body["number"] == 1
    assert body["events"][0]["event_type"] == "created"


def test_solicitacao_sem_ativo_e_ativo_arquivado(auth_client, operator):
    client = auth_client(operator)
    missing = client.post(BASE, {"description": "Sem ativo"}, format="json")
    assert missing.status_code == 400
    assert "ativo" in str(missing.json()).lower()

    asset = AssetFactory(is_archived=True)
    archived = client.post(
        BASE, {"asset": str(asset.id), "description": "Arquivado"}, format="json"
    )
    assert archived.status_code == 400


def test_aprovacao_e_transicao_invalida(auth_client, analyst):
    order = open_order(status=MaintenanceOrder.Status.SOLICITADA)
    client = auth_client(analyst)
    response = client.post(
        f"{BASE}{order.id}/approve/",
        {"due_date": (timezone.localdate() + timedelta(days=7)).isoformat()},
        format="json",
    )
    assert response.status_code == 200
    assert response.json()["status"] == "aberta"
    order.refresh_from_db()
    transition(order, MaintenanceOrder.Status.EM_EXECUCAO, analyst)
    transition(order, MaintenanceOrder.Status.ENCERRADA, analyst, executed_service="Ajuste")
    invalid = client.post(f"{BASE}{order.id}/start/", {}, format="json")
    assert invalid.status_code == 400
    order.refresh_from_db()
    assert order.status == "encerrada"


def test_aprovacao_exige_prazo(auth_client, analyst):
    order = open_order(status=MaintenanceOrder.Status.SOLICITADA)
    order.due_date = None
    order.save(update_fields=["due_date"])
    response = auth_client(analyst).post(f"{BASE}{order.id}/approve/", {}, format="json")
    assert response.status_code == 400
    assert "prazo" in str(response.json()).lower()


def test_cancelamento_exige_justificativa(auth_client, analyst):
    order = open_order(status=MaintenanceOrder.Status.SOLICITADA)
    client = auth_client(analyst)
    without = client.post(f"{BASE}{order.id}/cancel/", {}, format="json")
    assert without.status_code == 400
    with_reason = client.post(
        f"{BASE}{order.id}/cancel/", {"cancel_reason": "Equipamento desativado"}, format="json"
    )
    assert with_reason.status_code == 200
    order.refresh_from_db()
    assert order.status == "cancelada"
    assert order.cancel_reason


def test_reabertura_redefine_prazo(auth_client, analyst, mechanic):
    order = open_order(status=MaintenanceOrder.Status.ABERTA, assignee=mechanic)
    transition(order, MaintenanceOrder.Status.EM_EXECUCAO, mechanic)
    transition(order, MaintenanceOrder.Status.ENCERRADA, mechanic, executed_service="Serviço")
    client = auth_client(analyst)
    response = client.post(
        f"{BASE}{order.id}/reopen/",
        {"due_date": (timezone.localdate() + timedelta(days=10)).isoformat()},
        format="json",
    )
    assert response.status_code == 200
    order.refresh_from_db()
    assert order.status == "aberta"
    assert order.closed_at is None
    assert order.due_date == timezone.localdate() + timedelta(days=10)


def test_atribuicao_responsavel_regras(auth_client, analyst, mechanic, operator):
    order = open_order(status=MaintenanceOrder.Status.ABERTA)
    third = MaintenanceFactory()

    assigned = auth_client(analyst).post(
        f"{BASE}{order.id}/assign/", {"assignee": str(mechanic.id)}, format="json"
    )
    assert assigned.status_code == 200
    order.refresh_from_db()
    assert order.assignee_id == mechanic.id
    assert order.events.filter(event_type=OrderEvent.Type.ASSIGNED).exists()

    forbidden = auth_client(mechanic).post(
        f"{BASE}{order.id}/assign/", {"assignee": str(third.id)}, format="json"
    )
    assert forbidden.status_code == 403
    order.refresh_from_db()
    assert order.assignee_id == mechanic.id

    second = open_order(status=MaintenanceOrder.Status.ABERTA)
    self_assigned = auth_client(mechanic).post(
        f"{BASE}{second.id}/assign/", {"assignee": str(mechanic.id)}, format="json"
    )
    assert self_assigned.status_code == 200
    second.refresh_from_db()
    assert second.assignee_id == mechanic.id

    operator_forbidden = auth_client(operator).post(
        f"{BASE}{second.id}/assign/", {"assignee": str(operator.id)}, format="json"
    )
    assert operator_forbidden.status_code == 403


def test_inicio_e_encerramento_pelo_responsavel(auth_client, mechanic):
    order = open_order(status=MaintenanceOrder.Status.ABERTA, assignee=mechanic)
    client = auth_client(mechanic)
    started = client.post(f"{BASE}{order.id}/start/", {}, format="json")
    assert started.status_code == 200
    order.refresh_from_db()
    assert order.status == "em_execucao"
    assert order.started_at is not None

    missing = client.post(f"{BASE}{order.id}/close/", {}, format="json")
    assert missing.status_code == 400
    closed = client.post(
        f"{BASE}{order.id}/close/",
        {"executed_service": "Substituição do rolamento", "hours_worked": "2.5"},
        format="json",
    )
    assert closed.status_code == 200
    order.refresh_from_db()
    assert order.status == "encerrada"
    assert order.executed_service
    assert order.closed_at is not None
    assert order.hours_worked == 2.5


def test_manutencao_nao_encerra_ordem_alheia(auth_client, mechanic):
    other = MaintenanceFactory()
    order = open_order(status=MaintenanceOrder.Status.EM_EXECUCAO, assignee=other)
    response = auth_client(mechanic).post(
        f"{BASE}{order.id}/close/",
        {"executed_service": "Tentativa"},
        format="json",
    )
    assert response.status_code == 403


def test_limite_de_cinco_dias_na_anotacao():
    from apps.maintenance.services import classify_due_date

    today = timezone.localdate()
    cases = [
        (today + timedelta(days=4), "vencendo"),
        (today + timedelta(days=5), "vencendo"),
        (today + timedelta(days=6), "no_prazo"),
        (today - timedelta(days=1), "atrasada"),
    ]
    for due, expected in cases:
        order = open_order(status=MaintenanceOrder.Status.ABERTA, due_days=0)
        order.due_date = due
        assert classify_due_date(order, today) == expected


def test_encerramento_fora_do_prazo_marca_indicador(analyst):
    order = open_order(status=MaintenanceOrder.Status.ABERTA, due_days=-2)
    transition(order, MaintenanceOrder.Status.EM_EXECUCAO, analyst)
    transition(
        order,
        MaintenanceOrder.Status.ENCERRADA,
        analyst,
        executed_service="Serviço emergencial",
    )
    order.refresh_from_db()
    assert order.closed_late is True


def test_desativacao_mantem_ordem_sem_responsavel_ativo(auth_client, admin, mechanic):
    order = open_order(status=MaintenanceOrder.Status.ABERTA, assignee=mechanic)
    response = auth_client(admin).post(f"/api/v1/accounts/users/{mechanic.id}/deactivate/")
    assert response.status_code == 200
    order.refresh_from_db()
    assert order.assignee_id == mechanic.id
    assert order.events.filter(note__icontains="sem responsável ativo").exists()
    listed = auth_client(admin).get(f"{BASE}?status=aberta").json()
    item = next(row for row in listed["results"] if row["id"] == str(order.id))
    assert item["assignee_display"] == "Sem responsável ativo"
    assert item["assignee_active"] is False


def test_historico_imutavel():
    order = open_order()
    event = order.events.create(event_type=OrderEvent.Type.NOTE, note="anotação")
    event.note = "alterado"
    with pytest.raises(ValidationError):
        event.save()
    with pytest.raises(ValidationError):
        event.delete()
    with pytest.raises(ValidationError):
        OrderEvent.objects.all().update(note="x")
    with pytest.raises(ValidationError):
        OrderEvent.objects.all().delete()


def test_transicoes_permitidas_estrutura():
    assert (
        MaintenanceOrder.Status.ENCERRADA
        in ALLOWED_TRANSITIONS[MaintenanceOrder.Status.EM_EXECUCAO]
    )
    assert (
        MaintenanceOrder.Status.EM_EXECUCAO
        not in ALLOWED_TRANSITIONS[MaintenanceOrder.Status.ENCERRADA]
    )


def test_filtros_individuais_e_combinados(auth_client, admin):
    asset_a = AssetFactory(name="Ativo A", code="A1")
    asset_b = AssetFactory(name="Ativo B", code="B1")
    order_a = open_order(asset=asset_a, due_days=2)
    order_b = open_order(asset=asset_b, due_days=20)
    client = auth_client(admin)

    by_unit = client.get(f"{BASE}?plant_unit={asset_a.plant_unit_id}").json()
    assert by_unit["count"] == 1
    assert by_unit["results"][0]["id"] == str(order_a.id)

    by_line = client.get(f"{BASE}?line={asset_b.line_id}").json()
    assert by_line["count"] == 1
    assert by_line["results"][0]["id"] == str(order_b.id)

    by_asset = client.get(f"{BASE}?asset={asset_a.id}").json()
    assert by_asset["count"] == 1

    combined = client.get(
        f"{BASE}?plant_unit={asset_a.plant_unit_id}&department={asset_a.department_id}"
        f"&status=aberta"
    ).json()
    assert combined["count"] == 1
    assert combined["summary"]["open_total"] == 1
    assert combined["summary"]["total"] == combined["count"]


def test_filtro_por_ativo_inclui_subativos(auth_client, admin):
    from apps.inventory.models import Asset

    parent = AssetFactory()
    child = Asset.objects.create(name="Subativo", code="SUB", line=parent.line, parent=parent)
    parent_order = open_order(asset=parent)
    child_order = open_order(asset=child)
    response = auth_client(admin).get(f"{BASE}?asset={parent.id}").json()
    numbers = {row["number"] for row in response["results"]}
    assert {parent_order.number, child_order.number} <= numbers


def test_paginacao_ordenacao_e_summary(auth_client, admin):
    asset = AssetFactory()
    for index in range(25):
        open_order(asset=asset, due_days=index)
    client = auth_client(admin)
    page = client.get(f"{BASE}?page=2&page_size=10&ordering=due_date").json()
    assert page["count"] == 25
    assert len(page["results"]) == 10
    assert page["summary"]["total"] == 25
    assert page["summary"]["open_total"] == 25
    assert page["summary"]["overdue"] == 0
    assert page["summary"]["due_soon"] == 6
    assert page["summary"]["on_time"] == 19

    priority_page = client.get(f"{BASE}?ordering=-priority").json()
    assert priority_page["count"] == 25


def test_export_csv_com_filtros_e_sem_resultado(auth_client, admin):
    asset = AssetFactory(name="Compressor Ação", code="CMP-1")
    for index in range(3):
        open_order(asset=asset, due_days=index)
    client = auth_client(admin)
    response = client.get(f"{BASE}export/?plant_unit={asset.plant_unit_id}")
    assert response.status_code == 200
    assert "text/csv" in response["Content-Type"]
    assert "attachment" in response["Content-Disposition"]
    body = b"".join(response.streaming_content).decode("utf-8")
    assert body.startswith("\ufeff")
    header = body.splitlines()[0].lstrip("\ufeff")
    assert header == (
        "numero;ativo;unidade_fabril;linha;situacao;prioridade;responsavel;prazo;data_abertura"
    )
    assert body.count("\r\n") >= 4
    assert "Compressor Ação" in body
    assert "Encerrada" not in body

    empty = client.get(f"{BASE}export/?status=cancelada")
    assert empty.status_code == 404
    assert "Não há dados" in empty.json()["detail"]


def test_export_traz_mais_que_uma_pagina(auth_client, admin):
    asset = AssetFactory()
    for _ in range(25):
        open_order(asset=asset)
    response = auth_client(admin).get(f"{BASE}export/?page_size=10")
    body = b"".join(response.streaming_content).decode("utf-8")
    data_lines = [line for line in body.splitlines() if line]
    assert len(data_lines) == 26  # cabeçalho + 25 ordens


def test_permissoes_por_perfil(auth_client, operator, mechanic, analyst):
    order = open_order(status=MaintenanceOrder.Status.ABERTA)
    assert auth_client(operator).post(f"{BASE}{order.id}/start/", {}).status_code == 403
    assert (
        auth_client(operator)
        .post(f"{BASE}{order.id}/close/", {"executed_service": "x"})
        .status_code
        == 403
    )
    assert auth_client(mechanic).post(f"{BASE}{order.id}/approve/", {}).status_code == 403
    pending = open_order(status=MaintenanceOrder.Status.SOLICITADA)
    assert auth_client(analyst).post(f"{BASE}{pending.id}/approve/", {}).status_code == 200


def test_detalhe_traz_linha_do_tempo(auth_client, analyst):
    order = open_order(status=MaintenanceOrder.Status.SOLICITADA)
    transition(order, MaintenanceOrder.Status.ABERTA, analyst)
    response = auth_client(analyst).get(f"{BASE}{order.id}/")
    assert response.status_code == 200
    body = response.json()
    assert len(body["events"]) == 1
    assert body["events"][0]["actor"]
    assert "due_state" in body


def test_analista_abre_ordem_direto(auth_client, analyst):
    asset = AssetFactory()
    response = auth_client(analyst).post(
        BASE,
        {
            "asset": str(asset.id),
            "description": "Ordem direta",
            "status": "aberta",
            "due_date": (timezone.localdate() + timedelta(days=3)).isoformat(),
        },
        format="json",
    )
    assert response.status_code == 201
    assert response.json()["status"] == "aberta"


def test_operador_nao_abre_ordem_direto(auth_client, operator):
    asset = AssetFactory()
    response = auth_client(operator).post(
        BASE,
        {
            "asset": str(asset.id),
            "description": "Tentativa",
            "status": "aberta",
            "due_date": (timezone.localdate() + timedelta(days=3)).isoformat(),
        },
        format="json",
    )
    assert response.status_code == 403
    assert not MaintenanceOrder.objects.exists()
