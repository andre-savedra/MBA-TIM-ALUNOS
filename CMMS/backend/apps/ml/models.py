from __future__ import annotations

import uuid

from django.conf import settings
from django.db import models


class AnomalyModel(models.Model):
    """Detector treinado para um ativo e o modo como ele roda."""

    class Deployment(models.TextChoices):
        NONE = "none", "Não implantado"
        BACKGROUND = "background", "Background no CMMS"
        EDGE = "edge", "Edge computing"

    class Origin(models.TextChoices):
        HISTORY = "historico", "Histórico do CMMS"
        IMPORT = "importado", "JSON importado"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    name = models.CharField(max_length=120)
    asset = models.ForeignKey(
        "inventory.Asset", on_delete=models.CASCADE, related_name="anomaly_models"
    )
    source = models.ForeignKey(
        "telemetry.TelemetrySource",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="anomaly_models",
    )
    data_origin = models.CharField(max_length=16, choices=Origin.choices, default=Origin.HISTORY)
    variables = models.JSONField(default=list)
    params = models.JSONField(default=dict)
    metrics = models.JSONField(default=dict)
    failure_marks = models.JSONField(default=list, blank=True)
    persistence = models.PositiveSmallIntegerField(default=3)
    max_gap_minutes = models.PositiveIntegerField(default=30)
    deployment = models.CharField(
        max_length=16, choices=Deployment.choices, default=Deployment.NONE, db_index=True
    )
    # Edge: endereço do Mosquitto local e tópico que o app vai escutar.
    edge_broker_url = models.CharField(max_length=255, blank=True, default="mqtt://127.0.0.1:1883")
    edge_topic = models.CharField(max_length=255, blank=True)
    edge_api_key = models.ForeignKey(
        "api_keys.ApiKey", on_delete=models.SET_NULL, null=True, blank=True, related_name="+"
    )
    edge_last_seen_at = models.DateTimeField(null=True, blank=True)
    edge_status = models.JSONField(default=dict, blank=True)
    # Estado da avaliação contínua.
    last_score = models.FloatField(null=True, blank=True)
    last_status = models.CharField(max_length=16, blank=True, default="")
    last_reading_at = models.DateTimeField(null=True, blank=True)
    consecutive = models.PositiveIntegerField(default=0)
    readings_evaluated = models.PositiveIntegerField(default=0)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="+"
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]
        verbose_name = "modelo detector de anomalias"
        verbose_name_plural = "modelos detectores de anomalias"

    def __str__(self) -> str:
        return f"{self.name} ({self.asset.name})"


class AnomalyEvent(models.Model):
    """Episódio detectado (N leituras anômalas seguidas) e a ordem que gerou."""

    class Origin(models.TextChoices):
        BACKGROUND = "background", "Background no CMMS"
        EDGE = "edge", "Edge computing"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    model = models.ForeignKey(AnomalyModel, on_delete=models.CASCADE, related_name="events")
    reading_at = models.DateTimeField()
    score = models.FloatField()
    threshold = models.FloatField()
    contributions = models.JSONField(default=list)
    origin = models.CharField(max_length=16, choices=Origin.choices)
    order = models.ForeignKey(
        "maintenance.MaintenanceOrder",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="anomaly_events",
    )
    order_created = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        constraints = [
            models.UniqueConstraint(fields=["model", "reading_at"], name="ml_evento_unico")
        ]
        verbose_name = "evento de anomalia"
        verbose_name_plural = "eventos de anomalia"
