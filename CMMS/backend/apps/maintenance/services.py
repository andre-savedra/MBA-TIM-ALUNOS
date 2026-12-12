from __future__ import annotations

from datetime import date, timedelta

from django.conf import settings
from django.db import transaction
from django.db.models import Case, CharField, Q, Value, When
from django.utils import timezone
from rest_framework.exceptions import PermissionDenied, ValidationError

from apps.maintenance.models import OPEN_STATUSES, MaintenanceOrder, OrderEvent

ALLOWED_TRANSITIONS: dict[str, set[str]] = {
    MaintenanceOrder.Status.SOLICITADA: {
        MaintenanceOrder.Status.ABERTA,
        MaintenanceOrder.Status.CANCELADA,
    },
    MaintenanceOrder.Status.ABERTA: {
        MaintenanceOrder.Status.EM_EXECUCAO,
        MaintenanceOrder.Status.CANCELADA,
    },
    MaintenanceOrder.Status.EM_EXECUCAO: {
        MaintenanceOrder.Status.ENCERRADA,
        MaintenanceOrder.Status.CANCELADA,
    },
    MaintenanceOrder.Status.ENCERRADA: {MaintenanceOrder.Status.ABERTA},
    MaintenanceOrder.Status.CANCELADA: set(),
}

# Capacidade exigida por transição (além do perfil).
TRANSITION_CAPABILITY = {
    (MaintenanceOrder.Status.SOLICITADA, MaintenanceOrder.Status.ABERTA): "orders.manage",
    (MaintenanceOrder.Status.SOLICITADA, MaintenanceOrder.Status.CANCELADA): "orders.cancel",
    (MaintenanceOrder.Status.ABERTA, MaintenanceOrder.Status.EM_EXECUCAO): "orders.transition",
    (MaintenanceOrder.Status.ABERTA, MaintenanceOrder.Status.CANCELADA): "orders.cancel",
    (MaintenanceOrder.Status.EM_EXECUCAO, MaintenanceOrder.Status.ENCERRADA): "orders.close",
    (MaintenanceOrder.Status.EM_EXECUCAO, MaintenanceOrder.Status.CANCELADA): "orders.cancel",
    (MaintenanceOrder.Status.ENCERRADA, MaintenanceOrder.Status.ABERTA): "orders.reopen",
}

DUE_SOON_DAYS = getattr(settings, "DASHBOARD_DUE_SOON_DAYS", 5)


def classify_due_date(order: MaintenanceOrder, today: date | None = None) -> str:
    """Classifica o prazo sempre em relação à data corrente (nunca persistido)."""

    if order.status not in OPEN_STATUSES or order.due_date is None:
        return "no_prazo"
    today = today or timezone.localdate()
    if order.due_date < today:
        return "atrasada"
    if order.due_date <= today + timedelta(days=DUE_SOON_DAYS):
        return "vencendo"
    return "no_prazo"


def with_due_state(queryset, today: date | None = None):  # noqa: ANN001, ANN201
    today = today or timezone.localdate()
    soon = today + timedelta(days=DUE_SOON_DAYS)
    open_condition = Q(status__in=OPEN_STATUSES)
    return queryset.annotate(
        due_state=Case(
            When(open_condition & Q(due_date__lt=today), then=Value("atrasada")),
            When(
                open_condition & Q(due_date__gte=today) & Q(due_date__lte=soon),
                then=Value("vencendo"),
            ),
            default=Value("no_prazo"),
            output_field=CharField(),
        )
    )


def summary_counts(queryset, *, closed_from=None, closed_to=None) -> dict:  # noqa: ANN001
    today = timezone.localdate()
    soon = today + timedelta(days=DUE_SOON_DAYS)
    open_qs = queryset.filter(status__in=OPEN_STATUSES)
    closed_qs = queryset.filter(status=MaintenanceOrder.Status.ENCERRADA)
    if closed_from:
        closed_qs = closed_qs.filter(closed_at__date__gte=closed_from)
    if closed_to:
        closed_qs = closed_qs.filter(closed_at__date__lte=closed_to)
    return {
        "total": queryset.count(),
        "open_total": open_qs.count(),
        "overdue": open_qs.filter(due_date__lt=today).count(),
        "due_soon": open_qs.filter(due_date__gte=today, due_date__lte=soon).count(),
        "on_time": open_qs.filter(Q(due_date__gt=soon) | Q(due_date__isnull=True)).count(),
        "closed": closed_qs.count(),
        "closed_late": closed_qs.filter(closed_late=True).count(),
        "due_soon_days": DUE_SOON_DAYS,
        "requests": queryset.filter(status=MaintenanceOrder.Status.SOLICITADA).count(),
    }


def _require(user, capability: str) -> None:
    from apps.accounts.permissions import has_capability

    if not has_capability(user, capability):
        raise PermissionDenied("Seu perfil não possui permissão para esta operação.")


def _event(order, actor, event_type, note="", **kwargs):  # noqa: ANN001, ANN003
    return OrderEvent.objects.create(
        order=order,
        actor=actor,
        event_type=event_type,
        note=note,
        **kwargs,
    )


@transaction.atomic
def create_request(
    *,
    asset,
    description: str,
    priority: str,
    user,
    due_date=None,
    status: str = MaintenanceOrder.Status.SOLICITADA,
):  # noqa: ANN001
    from apps.inventory.models import Asset

    if not description or not description.strip():
        raise ValidationError({"description": "A descrição é obrigatória."})
    if asset is None:
        raise ValidationError({"asset": "O ativo é obrigatório."})
    if not isinstance(asset, Asset) or not Asset.objects.filter(pk=asset.pk).exists():
        raise ValidationError({"asset": "Ativo inexistente ou arquivado."})
    if asset.is_archived:
        raise ValidationError({"asset": "Ativo inexistente ou arquivado."})
    if status == MaintenanceOrder.Status.ABERTA:
        _require(user, "orders.manage")
        if not due_date:
            raise ValidationError({"due_date": "Informe o prazo da ordem."})
    elif status != MaintenanceOrder.Status.SOLICITADA:
        raise ValidationError({"status": "Situação inicial inválida."})
    order = MaintenanceOrder.objects.create(
        asset=asset,
        description=description.strip(),
        priority=priority or MaintenanceOrder.Priority.MEDIA,
        due_date=due_date,
        status=status,
        created_by=user,
        opened_at=timezone.now() if status == MaintenanceOrder.Status.ABERTA else None,
    )
    _event(
        order,
        user,
        OrderEvent.Type.CREATED,
        note="Solicitação registrada."
        if status == MaintenanceOrder.Status.SOLICITADA
        else "Ordem aberta.",
        to_status=status,
        metadata={"description": order.description},
    )
    return order


@transaction.atomic
def transition(order: MaintenanceOrder, new_status: str, actor, **data) -> MaintenanceOrder:  # noqa: ANN001, ANN003
    order = MaintenanceOrder.objects.select_for_update().get(pk=order.pk)
    current = order.status
    if new_status not in MaintenanceOrder.Status.values:
        raise ValidationError({"status": "Situação inválida."})
    if new_status == current:
        raise ValidationError({"status": f"A ordem já está {order.get_status_display().lower()}."})
    if new_status not in ALLOWED_TRANSITIONS.get(current, set()):
        raise ValidationError(
            {
                "status": (
                    f"Transição inválida de '{order.get_status_display()}' para "
                    f"'{dict(MaintenanceOrder.Status.choices).get(new_status, new_status)}'."
                )
            }
        )
    capability = TRANSITION_CAPABILITY[(current, new_status)]
    _require(actor, capability)

    if (
        current == MaintenanceOrder.Status.ABERTA
        and new_status == MaintenanceOrder.Status.EM_EXECUCAO
    ):
        if actor.role == "manutencao":
            if order.assignee_id and order.assignee_id != actor.id:
                raise PermissionDenied("Apenas o responsável pela ordem pode iniciar a execução.")
            if order.assignee_id is None:
                order.assignee = actor
        order.started_at = timezone.now()

    if new_status == MaintenanceOrder.Status.ABERTA:
        due_date = data.get("due_date") or order.due_date
        if not due_date:
            raise ValidationError({"due_date": "Informe o prazo da ordem."})
        order.due_date = due_date
        if data.get("priority"):
            order.priority = data["priority"]
        if current == MaintenanceOrder.Status.SOLICITADA:
            order.opened_at = timezone.now()
        if current == MaintenanceOrder.Status.ENCERRADA:
            if not data.get("due_date"):
                raise ValidationError({"due_date": "Redefina o prazo ao reabrir a ordem."})
            order.closed_at = None
            order.closed_late = False
            order.started_at = None

    if new_status == MaintenanceOrder.Status.ENCERRADA:
        executed = (data.get("executed_service") or "").strip()
        if not executed:
            raise ValidationError({"executed_service": "Descreva o serviço executado."})
        hours = data.get("hours_worked")
        if hours is not None and hours < 0:
            raise ValidationError({"hours_worked": "As horas trabalhadas não podem ser negativas."})
        if actor.role == "manutencao" and order.assignee_id not in (None, actor.id):
            raise PermissionDenied("Apenas o responsável pela ordem pode encerrá-la.")
        order.executed_service = executed
        order.hours_worked = hours
        order.materials = data.get("materials", order.materials or "")
        order.closed_at = timezone.now()
        order.closed_late = bool(order.due_date and timezone.localdate() > order.due_date)

    if new_status == MaintenanceOrder.Status.CANCELADA:
        reason = (data.get("cancel_reason") or "").strip()
        if not reason:
            raise ValidationError({"cancel_reason": "Informe a justificativa do cancelamento."})
        order.cancel_reason = reason

    from_status = order.status
    order.status = new_status
    order.save()
    _event(
        order,
        actor,
        OrderEvent.Type.STATUS_CHANGED,
        note=data.get("note", ""),
        from_status=from_status,
        to_status=new_status,
        metadata={
            key: str(value)
            for key, value in data.items()
            if key
            in {
                "due_date",
                "priority",
                "cancel_reason",
                "executed_service",
                "hours_worked",
                "materials",
            }
        },
    )
    return order


@transaction.atomic
def assign(order: MaintenanceOrder, assignee, actor) -> MaintenanceOrder:  # noqa: ANN001
    from apps.accounts.permissions import has_capability

    order = MaintenanceOrder.objects.select_for_update().get(pk=order.pk)
    if not order.is_open:
        raise ValidationError({"detail": "Apenas ordens em aberto podem receber responsável."})
    if actor.role == "manutencao":
        if assignee is None or assignee.id != actor.id:
            raise PermissionDenied("O perfil manutenção só pode assumir ordens para si mesmo.")
        if order.assignee_id not in (None, actor.id):
            raise PermissionDenied("A ordem já possui outro responsável.")
    elif not has_capability(actor, "orders.assign"):
        raise PermissionDenied("Seu perfil não pode definir responsáveis.")
    if assignee is not None:
        if not getattr(assignee, "is_active", False):
            raise ValidationError({"assignee": "O responsável está inativo."})
        if assignee.role not in {"manutencao", "analista_manutencao", "admin"}:
            raise ValidationError({"assignee": "O usuário informado não executa manutenção."})
    previous = order.assignee_id
    order.assignee = assignee
    order.save(update_fields=["assignee", "updated_at"])
    _event(
        order,
        actor,
        OrderEvent.Type.ASSIGNED,
        note=f"Responsável alterado de {previous or 'ninguém'} para "
        f"{assignee.email if assignee else 'ninguém'}.",
        metadata={
            "previous_assignee": str(previous or ""),
            "assignee": str(assignee.id) if assignee else "",
        },
    )
    return order


@transaction.atomic
def update_order_fields(order: MaintenanceOrder, actor, **changes) -> MaintenanceOrder:  # noqa: ANN003
    _require(actor, "orders.manage")
    order = MaintenanceOrder.objects.select_for_update().get(pk=order.pk)
    if not order.is_open:
        raise ValidationError({"detail": "Somente ordens em aberto podem ser alteradas."})
    if "due_date" in changes and changes["due_date"] != order.due_date:
        _event(
            order,
            actor,
            OrderEvent.Type.DUE_CHANGED,
            note=f"Prazo alterado de {order.due_date} para {changes['due_date']}.",
            metadata={"from": str(order.due_date), "to": str(changes["due_date"])},
        )
        order.due_date = changes["due_date"]
    if "priority" in changes and changes["priority"] != order.priority:
        _event(
            order,
            actor,
            OrderEvent.Type.PRIORITY_CHANGED,
            note=f"Prioridade alterada de {order.priority} para {changes['priority']}.",
            metadata={"from": order.priority, "to": changes["priority"]},
        )
        order.priority = changes["priority"]
    order.save()
    return order


def mark_assignee_inactive(user, actor=None) -> int:  # noqa: ANN001
    """Mantém ordens abertas do usuário desativado para reatribuição explícita."""

    orders = MaintenanceOrder.objects.filter(assignee=user, status__in=OPEN_STATUSES)
    count = 0
    for order in orders:
        _event(
            order,
            actor or user,
            OrderEvent.Type.NOTE,
            note=(
                "Responsável desativado. A ordem está sem responsável ativo e "
                "precisa ser reatribuída."
            ),
            metadata={"assignee": str(user.pk), "assignee_active": False},
        )
        count += 1
    return count


def order_filters(queryset, params):  # noqa: ANN001, ANN201
    """Aplica os filtros do dashboard/export de forma compartilhada."""

    from apps.inventory.models import Asset

    plant_unit = params.get("plant_unit")
    if plant_unit:
        queryset = queryset.filter(asset__plant_unit_id=plant_unit)
    department = params.get("department")
    if department:
        queryset = queryset.filter(asset__department_id=department)
    line = params.get("line")
    if line:
        queryset = queryset.filter(asset__line_id=line)
    asset = params.get("asset")
    if asset:
        target = Asset.objects.filter(pk=asset).only("path").first()
        if target:
            queryset = queryset.filter(asset__path__startswith=target.path)
        else:
            queryset = queryset.none()
    status_param = params.get("status")
    if status_param:
        statuses = [value for value in status_param.split(",") if value]
        queryset = queryset.filter(status__in=statuses)
    priority = params.get("priority")
    if priority:
        queryset = queryset.filter(priority__in=[v for v in priority.split(",") if v])
    assignee = params.get("assignee")
    if assignee == "unassigned":
        queryset = queryset.filter(assignee__isnull=True)
    elif assignee:
        queryset = queryset.filter(assignee_id=assignee)
    due_from = params.get("due_from")
    if due_from:
        queryset = queryset.filter(due_date__gte=due_from)
    due_to = params.get("due_to")
    if due_to:
        queryset = queryset.filter(due_date__lte=due_to)
    search = (params.get("search") or "").strip()
    if search:
        queryset = queryset.filter(
            Q(number__icontains=search)
            | Q(description__icontains=search)
            | Q(asset__name__icontains=search)
            | Q(asset__code__icontains=search)
        )
    return queryset


def dashboard_summary(queryset, params=None) -> dict:  # noqa: ANN001
    params = params or {}
    return summary_counts(
        queryset,
        closed_from=params.get("closed_from"),
        closed_to=params.get("closed_to"),
    )
