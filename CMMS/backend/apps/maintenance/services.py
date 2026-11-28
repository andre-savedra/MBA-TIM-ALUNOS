"""Regras de negócio das ordens de manutenção."""

from __future__ import annotations

from datetime import timedelta

from django.conf import settings
from django.db.models import Case, Q, Value, When
from django.utils import timezone
from rest_framework.exceptions import PermissionDenied, ValidationError

from apps.accounts.models import Role
from apps.maintenance.models import (
    OPEN_STATUSES,
    MaintenanceOrder,
    OrderEvent,
    OrderStatus,
)

ALLOWED_TRANSITIONS: dict[str, set[str]] = {
    OrderStatus.REQUESTED: {OrderStatus.OPEN, OrderStatus.CANCELLED},
    OrderStatus.OPEN: {OrderStatus.IN_PROGRESS, OrderStatus.CLOSED, OrderStatus.CANCELLED},
    OrderStatus.IN_PROGRESS: {OrderStatus.CLOSED, OrderStatus.CANCELLED},
    OrderStatus.CLOSED: {OrderStatus.OPEN},
    OrderStatus.CANCELLED: set(),
}

ANALYST_ROLES = {Role.ADMIN, Role.ANALISTA}
MAINTENANCE_ROLES = {Role.ADMIN, Role.ANALISTA, Role.MANUTENCAO}


def default_due_date():
    return timezone.localdate() + timedelta(days=7)


def deadline_state_for(order: MaintenanceOrder) -> str:
    """Classifica o prazo de uma ordem em memória."""
    if order.status in {OrderStatus.CLOSED, OrderStatus.CANCELLED}:
        return "fechada"
    if order.due_date is None:
        return "sem_prazo"
    today = timezone.localdate()
    if order.due_date < today:
        return "atrasada"
    if order.due_date <= today + timedelta(days=settings.DASHBOARD_DUE_SOON_DAYS):
        return "vencendo"
    return "no_prazo"


def annotate_deadline_state(queryset):
    """Anota a classificação de prazo na consulta (sem persistir estado defasado)."""
    today = timezone.localdate()
    soon = today + timedelta(days=settings.DASHBOARD_DUE_SOON_DAYS)
    return queryset.annotate(
        deadline_status=Case(
            When(status__in=[OrderStatus.CLOSED, OrderStatus.CANCELLED], then=Value("fechada")),
            When(due_date__isnull=True, then=Value("sem_prazo")),
            When(due_date__lt=today, then=Value("atrasada")),
            When(due_date__lte=soon, then=Value("vencendo")),
            default=Value("no_prazo"),
        )
    )


def log_event(order, event_type: str, actor, *, message: str = "", from_status: str = "",
              to_status: str = "") -> OrderEvent:
    return OrderEvent.objects.create(
        order=order,
        event_type=event_type,
        actor=actor if getattr(actor, "pk", None) else None,
        message=message,
        from_status=from_status,
        to_status=to_status,
    )


def create_order(*, asset, title: str, description: str, priority: str, actor,
                 due_date=None) -> MaintenanceOrder:
    """Cria uma solicitação; analistas podem abrir a ordem já com prazo."""
    if asset.is_archived:
        raise ValidationError({"asset": "Ativo arquivado não aceita novas ordens."})

    is_analyst = getattr(actor, "role", None) in ANALYST_ROLES
    status = OrderStatus.OPEN if (is_analyst and due_date) else OrderStatus.REQUESTED

    order = MaintenanceOrder.objects.create(
        asset=asset,
        title=title.strip(),
        description=description.strip(),
        priority=priority,
        status=status,
        requested_by=actor if getattr(actor, "pk", None) else None,
        due_date=due_date if status == OrderStatus.OPEN else None,
        opened_at=timezone.now(),
    )
    log_event(order, "created", actor, to_status=order.status, message="Ordem criada.")
    return order


def _require_capability(actor, capability: str, message: str) -> None:
    from apps.accounts.permissions import has_capability

    if not has_capability(actor, capability):
        raise PermissionDenied(message)


def transition(order: MaintenanceOrder, new_status: str, actor, **data) -> MaintenanceOrder:
    """Aplica uma transição de situação validando regras e registrando histórico."""
    current = order.status
    if new_status not in ALLOWED_TRANSITIONS.get(current, set()):
        raise ValidationError(
            {
                "detail": f"Transição inválida: {current} → {new_status}. "
                f"Permitidas: {', '.join(sorted(ALLOWED_TRANSITIONS.get(current, set()))) or 'nenhuma'}."
            }
        )

    now = timezone.now()

    if new_status == OrderStatus.OPEN:
        if current == OrderStatus.CLOSED:
            _require_capability(actor, "orders.reopen", "Apenas analistas podem reabrir ordens.")
            order.closed_at = None
            order.closed_late = False
            order.due_date = data.get("due_date") or default_due_date()
            message = "Ordem reaberta."
        else:
            _require_capability(actor, "orders.assign", "Apenas analistas podem aprovar ordens.")
            order.due_date = data.get("due_date") or order.due_date or default_due_date()
            if data.get("priority"):
                order.priority = data["priority"]
            message = "Solicitação aprovada e ordem aberta."

    elif new_status == OrderStatus.IN_PROGRESS:
        _require_capability(actor, "orders.progress", "Perfil sem permissão para iniciar ordens.")
        if actor.pk != order.assignee_id and getattr(actor, "role", None) not in ANALYST_ROLES:
            raise PermissionDenied("Apenas o responsável pode iniciar a execução desta ordem.")
        if order.assignee_id is None:
            order.assignee = actor if actor.pk else None
        order.started_at = now
        message = "Execução iniciada."

    elif new_status == OrderStatus.CLOSED:
        if getattr(actor, "role", None) not in ANALYST_ROLES and actor.pk != order.assignee_id:
            raise PermissionDenied("Apenas o responsável ou um analista pode encerrar a ordem.")
        executed = (data.get("executed_service") or "").strip()
        if not executed:
            raise ValidationError(
                {"executed_service": "Descreva o serviço executado para encerrar a ordem."}
            )
        order.executed_service = executed
        order.hours_worked = data.get("hours_worked")
        order.materials = (data.get("materials") or "").strip()
        order.closed_at = now
        order.closed_late = bool(order.due_date and order.due_date < timezone.localdate())
        message = "Ordem encerrada."

    elif new_status == OrderStatus.CANCELLED:
        _require_capability(actor, "orders.cancel", "Apenas analistas podem cancelar ordens.")
        reason = (data.get("reason") or "").strip()
        if not reason:
            raise ValidationError({"reason": "Informe o motivo do cancelamento."})
        order.cancellation_reason = reason
        order.closed_at = now
        message = f"Ordem cancelada: {reason}"

    else:  # pragma: no cover - proteção contra estados futuros
        raise ValidationError({"detail": "Transição não suportada."})

    order.status = new_status
    order.save()
    log_event(
        order,
        "status_changed",
        actor,
        message=message,
        from_status=current,
        to_status=new_status,
    )
    return order


def assign_order(order: MaintenanceOrder, actor, assignee) -> MaintenanceOrder:
    """Atribui responsável respeitando o limite do perfil manutenção."""
    role = getattr(actor, "role", None)
    if role == Role.MANUTENCAO:
        if assignee is None or assignee.pk != actor.pk:
            raise PermissionDenied("Você só pode assumir ordens para você mesmo.")
        if order.assignee_id not in (None, actor.pk):
            raise PermissionDenied("Esta ordem já possui outro responsável.")
    elif role not in ANALYST_ROLES:
        raise PermissionDenied("Seu perfil não pode atribuir responsáveis.")

    if assignee is not None:
        if assignee.role not in MAINTENANCE_ROLES or not assignee.is_active:
            raise ValidationError(
                {"assignee": "O responsável precisa ser um usuário de manutenção ativo."}
            )

    previous = order.assignee.email if order.assignee_id else None
    order.assignee = assignee
    order.save(update_fields=["assignee", "updated_at"])
    log_event(
        order,
        "assigned",
        actor,
        message=f"Responsável: {previous or 'nenhum'} → {assignee.email if assignee else 'nenhum'}",
    )
    return order


def filter_orders(queryset, params, user=None):
    """Aplica os filtros compartilhados entre listagem, resumo e exportação."""
    if value := params.get("plant_unit"):
        queryset = queryset.filter(asset__line__department__plant_unit_id=value)
    if value := params.get("department"):
        queryset = queryset.filter(asset__line__department_id=value)
    if value := params.get("line"):
        queryset = queryset.filter(asset__line_id=value)
    if value := params.get("asset"):
        queryset = queryset.filter(asset_id=value)
    if value := params.get("status"):
        statuses = [s for s in value.split(",") if s]
        queryset = queryset.filter(status__in=statuses)
    if value := params.get("priority"):
        queryset = queryset.filter(priority__in=[p for p in value.split(",") if p])
    if value := params.get("assignee"):
        if value == "me":
            queryset = queryset.filter(assignee=user)
        elif value == "none":
            queryset = queryset.filter(assignee__isnull=True)
        else:
            queryset = queryset.filter(assignee_id=value)
    if value := params.get("due_from"):
        queryset = queryset.filter(due_date__gte=value)
    if value := params.get("due_to"):
        queryset = queryset.filter(due_date__lte=value)
    if value := params.get("closed_from"):
        queryset = queryset.filter(closed_at__date__gte=value)
    if value := params.get("closed_to"):
        queryset = queryset.filter(closed_at__date__lte=value)
    if value := params.get("search"):
        query = Q(title__icontains=value) | Q(description__icontains=value)
        if value.upper().startswith("OM-"):
            try:
                query |= Q(pk=int(value.upper().replace("OM-", "")))
            except ValueError:
                pass
        queryset = queryset.filter(query)
    return queryset


def build_summary(queryset, params) -> dict:
    """Contagens usadas pelos cartões do dashboard."""
    total = queryset.count()
    open_qs = queryset.filter(status__in=OPEN_STATUSES)
    overdue = open_qs.filter(due_date__lt=timezone.localdate()).count()
    soon = timezone.localdate() + timedelta(days=settings.DASHBOARD_DUE_SOON_DAYS)
    due_soon = open_qs.filter(
        due_date__gte=timezone.localdate(), due_date__lte=soon
    ).count()
    closed_qs = queryset.filter(status=OrderStatus.CLOSED)
    closed_period = closed_qs.count()
    return {
        "total": total,
        "open": open_qs.count(),
        "overdue": overdue,
        "due_soon": due_soon,
        "closed": closed_qs.count(),
        "closed_period": closed_period,
    }


def events_for(order):
    return order.events.select_related("actor").order_by("created_at", "id")
