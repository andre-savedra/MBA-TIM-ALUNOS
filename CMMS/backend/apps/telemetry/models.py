"""Modelos de telemetria industrial: fontes conectadas e mensagens brutas."""

from __future__ import annotations

from datetime import timedelta

from django.conf import settings
from django.db import models
from django.utils import timezone

from apps.inventory.models import Asset


class TelemetrySource(models.Model):
    """Conexão IIoT de um ativo (tópico MQTT e variáveis esperadas)."""

    asset = models.OneToOneField(Asset, on_delete=models.CASCADE, related_name="telemetry_source")
    topic = models.CharField("tópico MQTT", max_length=200, unique=True)
    variables = models.JSONField("variáveis esperadas", default=list, blank=True)
    is_active = models.BooleanField("ativa", default=True)
    offline_after_seconds = models.PositiveIntegerField(
        "sem comunicação após (s)", default=settings.TELEMETRY_OFFLINE_AFTER_SECONDS
    )
    last_message_at = models.DateTimeField("última mensagem", null=True, blank=True)
    created_at = models.DateTimeField(default=timezone.now)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "fonte de telemetria"
        verbose_name_plural = "fontes de telemetria"
        ordering = ["asset__path"]

    def __str__(self) -> str:
        return f"{self.asset.code} → {self.topic}"

    @property
    def is_offline(self) -> bool:
        if not self.is_active:
            return True
        if self.last_message_at is None:
            return True
        limit = timezone.now() - timedelta(seconds=self.offline_after_seconds)
        return self.last_message_at < limit

    @property
    def communication_status(self) -> str:
        if not self.is_active:
            return "inativa"
        return "sem_comunicacao" if self.is_offline else "conectado"


class TelemetryMessage(models.Model):
    """Mensagem recebida do broker, preservada exatamente como chegou."""

    STATUS_CHOICES = [
        ("accepted", "Aceita"),
        ("unlinked", "Não vinculada"),
        ("rejected", "Rejeitada"),
    ]

    source = models.ForeignKey(
        TelemetrySource, on_delete=models.SET_NULL, null=True, blank=True, related_name="messages"
    )
    topic = models.CharField("tópico", max_length=200, db_index=True)
    payload = models.JSONField("payload", null=True, blank=True)
    raw_payload = models.TextField("payload bruto", blank=True)
    received_at = models.DateTimeField("recebida em", default=timezone.now)
    status = models.CharField(max_length=16, choices=STATUS_CHOICES, default="accepted")
    error = models.TextField("erro", blank=True)

    class Meta:
        verbose_name = "mensagem de telemetria"
        verbose_name_plural = "mensagens de telemetria"
        ordering = ["-received_at", "-id"]
        indexes = [
            models.Index(fields=["source", "received_at"]),
            models.Index(fields=["topic", "received_at"]),
        ]

    def __str__(self) -> str:
        return f"{self.topic} @ {self.received_at:%Y-%m-%d %H:%M:%S}"
