from __future__ import annotations

import uuid

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models, transaction
from django.db.models import Max

OPEN_STATUSES = ("solicitada", "aberta", "em_execucao")


class OrderEventQuerySet(models.QuerySet):
    """Histórico append-only: bloqueia update/delete em massa."""

    def update(self, **kwargs):  # noqa: ANN003
        raise ValidationError("O histórico da ordem é imutável e não pode ser editado.")

    def delete(self):
        raise ValidationError("O histórico da ordem é imutável e não pode ser removido.")


class MaintenanceOrder(models.Model):
    class Status(models.TextChoices):
        SOLICITADA = "solicitada", "Solicitada"
        ABERTA = "aberta", "Aberta"
        EM_EXECUCAO = "em_execucao", "Em execução"
        ENCERRADA = "encerrada", "Encerrada"
        CANCELADA = "cancelada", "Cancelada"

    class Priority(models.TextChoices):
        BAIXA = "baixa", "Baixa"
        MEDIA = "media", "Média"
        ALTA = "alta", "Alta"
        CRITICA = "critica", "Crítica"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    number = models.PositiveIntegerField(unique=True, null=True, blank=True, editable=False)
    asset = models.ForeignKey(
        "inventory.Asset", on_delete=models.PROTECT, related_name="maintenance_orders"
    )
    description = models.TextField()
    priority = models.CharField(max_length=16, choices=Priority.choices, default=Priority.MEDIA)
    due_date = models.DateField(null=True, blank=True)
    status = models.CharField(
        max_length=20, choices=Status.choices, default=Status.SOLICITADA, db_index=True
    )
    assignee = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="assigned_orders",
    )
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="created_orders",
    )
    executed_service = models.TextField(blank=True)
    hours_worked = models.DecimalField(max_digits=6, decimal_places=2, null=True, blank=True)
    materials = models.TextField(blank=True)
    cancel_reason = models.TextField(blank=True)
    opened_at = models.DateTimeField(null=True, blank=True)
    started_at = models.DateTimeField(null=True, blank=True)
    closed_at = models.DateTimeField(null=True, blank=True)
    closed_late = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]
        verbose_name = "ordem de manutenção"
        verbose_name_plural = "ordens de manutenção"

    def __str__(self) -> str:
        return f"OM-{self.number} - {self.asset.name}"

    @property
    def is_open(self) -> bool:
        return self.status in OPEN_STATUSES

    @property
    def due_state(self) -> str:
        cached = getattr(self, "_due_state_cache", None)
        if cached:
            return cached
        from apps.maintenance.services import classify_due_date

        return classify_due_date(self)

    @due_state.setter
    def due_state(self, value: str) -> None:
        # Permite receber o valor anotado pelo queryset sem perder o fallback.
        self._due_state_cache = value

    def save(self, *args, **kwargs):  # noqa: ANN002, ANN003
        if self.number is None:
            with transaction.atomic():
                current = MaintenanceOrder.objects.aggregate(m=Max("number"))["m"] or 0
                self.number = current + 1
                super().save(*args, **kwargs)
            return
        super().save(*args, **kwargs)


class OrderEvent(models.Model):
    """Linha do tempo imutável da ordem (append-only)."""

    class Type(models.TextChoices):
        CREATED = "created", "Criação"
        STATUS_CHANGED = "status_changed", "Mudança de situação"
        ASSIGNED = "assigned", "Atribuição"
        DUE_CHANGED = "due_changed", "Prazo alterado"
        PRIORITY_CHANGED = "priority_changed", "Prioridade alterada"
        NOTE = "note", "Anotação"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    order = models.ForeignKey(MaintenanceOrder, on_delete=models.CASCADE, related_name="events")
    event_type = models.CharField(max_length=24, choices=Type.choices)
    from_status = models.CharField(max_length=20, blank=True, default="")
    to_status = models.CharField(max_length=20, blank=True, default="")
    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="order_events",
    )
    note = models.TextField(blank=True)
    metadata = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    objects = OrderEventQuerySet.as_manager()

    class Meta:
        ordering = ["created_at"]
        verbose_name = "evento da ordem"
        verbose_name_plural = "eventos da ordem"

    def save(self, *args, **kwargs):  # noqa: ANN002, ANN003
        if not self._state.adding:
            raise ValidationError("O histórico da ordem é imutável e não pode ser editado.")
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):  # noqa: ANN002, ANN003
        raise ValidationError("O histórico da ordem é imutável e não pode ser removido.")
