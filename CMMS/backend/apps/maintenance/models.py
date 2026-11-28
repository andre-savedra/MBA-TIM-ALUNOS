"""Solicitações e ordens de manutenção com histórico imutável."""

from __future__ import annotations

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models
from django.utils import timezone

from apps.inventory.models import Asset


class OrderPriority(models.TextChoices):
    BAIXA = "baixa", "Baixa"
    MEDIA = "media", "Média"
    ALTA = "alta", "Alta"
    CRITICA = "critica", "Crítica"


class OrderStatus(models.TextChoices):
    REQUESTED = "solicitada", "Solicitada"
    OPEN = "aberta", "Aberta"
    IN_PROGRESS = "em_execucao", "Em execução"
    CLOSED = "encerrada", "Encerrada"
    CANCELLED = "cancelada", "Cancelada"


OPEN_STATUSES = (OrderStatus.REQUESTED, OrderStatus.OPEN, OrderStatus.IN_PROGRESS)


class MaintenanceOrder(models.Model):
    asset = models.ForeignKey(Asset, on_delete=models.PROTECT, related_name="orders")
    title = models.CharField("assunto", max_length=160)
    description = models.TextField("descrição")
    priority = models.CharField(
        "prioridade", max_length=16, choices=OrderPriority.choices, default=OrderPriority.MEDIA
    )
    status = models.CharField(
        "situação", max_length=20, choices=OrderStatus.choices, default=OrderStatus.REQUESTED
    )
    requested_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="requested_orders",
    )
    assignee = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="assigned_orders",
        verbose_name="responsável",
    )
    due_date = models.DateField("prazo", null=True, blank=True)
    opened_at = models.DateTimeField("aberta em", default=timezone.now)
    started_at = models.DateTimeField("iniciada em", null=True, blank=True)
    closed_at = models.DateTimeField("encerrada em", null=True, blank=True)
    executed_service = models.TextField("serviço executado", blank=True)
    hours_worked = models.DecimalField(
        "horas trabalhadas", max_digits=7, decimal_places=2, null=True, blank=True
    )
    materials = models.TextField("materiais utilizados", blank=True)
    cancellation_reason = models.TextField("motivo do cancelamento", blank=True)
    closed_late = models.BooleanField("encerrada fora do prazo", default=False)
    created_at = models.DateTimeField(default=timezone.now)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "ordem de manutenção"
        verbose_name_plural = "ordens de manutenção"
        ordering = ["-opened_at", "-id"]
        indexes = [
            models.Index(fields=["status", "due_date"]),
            models.Index(fields=["asset", "status"]),
        ]

    def __str__(self) -> str:
        return f"{self.number} - {self.title}"

    @property
    def number(self) -> str:
        return f"OM-{self.pk:05d}" if self.pk else "OM-nova"

    @property
    def is_open(self) -> bool:
        return self.status in OPEN_STATUSES

    @property
    def deadline_state(self) -> str:
        from apps.maintenance.services import deadline_state_for

        return deadline_state_for(self)


class OrderEvent(models.Model):
    """Histórico append-only da ordem."""

    EVENT_TYPES = [
        ("created", "Criada"),
        ("status_changed", "Situação alterada"),
        ("assigned", "Responsável alterado"),
        ("due_changed", "Prazo alterado"),
        ("priority_changed", "Prioridade alterada"),
        ("commented", "Comentário"),
    ]

    order = models.ForeignKey(
        MaintenanceOrder, on_delete=models.CASCADE, related_name="events"
    )
    event_type = models.CharField(max_length=24, choices=EVENT_TYPES)
    from_status = models.CharField(max_length=20, blank=True)
    to_status = models.CharField(max_length=20, blank=True)
    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True
    )
    message = models.TextField(blank=True)
    created_at = models.DateTimeField(default=timezone.now)

    class Meta:
        verbose_name = "evento da ordem"
        verbose_name_plural = "eventos da ordem"
        ordering = ["created_at", "id"]
        indexes = [models.Index(fields=["order", "created_at"])]

    def __str__(self) -> str:
        return f"{self.order_id}:{self.event_type}"

    def save(self, *args, **kwargs):
        if not self._state.adding:
            raise ValidationError("O histórico da ordem é imutável.")
        return super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValidationError("O histórico da ordem não pode ser removido.")
