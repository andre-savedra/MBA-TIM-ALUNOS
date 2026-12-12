from __future__ import annotations

import uuid

from django.conf import settings
from django.db import models


class AnomalyDetector(models.Model):
    """Modelo treinado no CMMS para um ativo (média/desvio + limiar por variável)."""

    class Origin(models.TextChoices):
        HISTORY = "history", "Histórico do ativo"
        IMPORT = "import", "JSON importado"

    class Deployment(models.TextChoices):
        NONE = "none", "Nenhum"
        BACKGROUND = "background", "Background no CMMS"
        EDGE = "edge", "Edge computing"

    class RuntimeStatus(models.TextChoices):
        OK = "ok", "OK"
        ANOMALY = "anomalia", "Anomalia"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    name = models.CharField(max_length=120)
    asset = models.ForeignKey(
        "inventory.Asset", on_delete=models.PROTECT, related_name="anomaly_detectors"
    )
    source = models.ForeignKey(
        "telemetry.TelemetrySource",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="anomaly_detectors",
    )
    origin = models.CharField(max_length=16, choices=Origin.choices, default=Origin.HISTORY)
    variables = models.JSONField(default=list)
    params = models.JSONField(default=dict)
    metrics = models.JSONField(default=dict)
    failures_marked = models.JSONField(default=list)
    persistence = models.PositiveSmallIntegerField(default=3)
    max_gap_minutes = models.PositiveIntegerField(default=30)

    deployment = models.CharField(
        max_length=16, choices=Deployment.choices, default=Deployment.NONE
    )
    edge_broker_url = models.CharField(max_length=255, blank=True)
    edge_topic = models.CharField(max_length=255, blank=True)
    edge_api_key = models.ForeignKey(
        "api_keys.ApiKey",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="ml_detectors",
    )
    edge_last_contact_at = models.DateTimeField(null=True, blank=True)
    edge_status = models.JSONField(default=dict, blank=True)

    last_score = models.FloatField(null=True, blank=True)
    last_status = models.CharField(
        max_length=16, choices=RuntimeStatus.choices, blank=True, default=""
    )
    last_reading_at = models.DateTimeField(null=True, blank=True)
    consecutive = models.PositiveIntegerField(default=0)
    evaluated = models.PositiveIntegerField(default=0)

    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="anomaly_detectors",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]
        verbose_name = "detector de anomalias"
        verbose_name_plural = "detectores de anomalias"

    def __str__(self) -> str:
        return f"{self.name} ({self.asset.code})"

    @property
    def threshold(self) -> float:
        return float((self.params or {}).get("threshold") or 0.0)

    def runtime_state(self) -> dict:
        return {
            "last_reading_at": self.last_reading_at.isoformat() if self.last_reading_at else None,
            "consecutive": self.consecutive,
            "evaluated": self.evaluated,
            "last_score": self.last_score,
            "last_status": self.last_status or None,
        }


class AnomalyEvent(models.Model):
    """Episódio confirmado (N leituras anômalas seguidas).

    A restrição única ``(detector, reading_at)`` torna idempotente o reenvio do
    mesmo episódio pelo app edge.
    """

    class Origin(models.TextChoices):
        BACKGROUND = "background", "CMMS"
        EDGE = "edge", "Edge"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    detector = models.ForeignKey(AnomalyDetector, on_delete=models.CASCADE, related_name="events")
    reading_at = models.DateTimeField()
    score = models.FloatField()
    threshold = models.FloatField()
    contributions = models.JSONField(default=list, blank=True)
    origin = models.CharField(max_length=16, choices=Origin.choices)
    hostname = models.CharField(max_length=120, blank=True)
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
        ordering = ["-reading_at"]
        verbose_name = "episódio de anomalia"
        verbose_name_plural = "episódios de anomalia"
        constraints = [
            models.UniqueConstraint(
                fields=["detector", "reading_at"], name="uniq_anomaly_detector_reading"
            )
        ]

    def __str__(self) -> str:
        return f"{self.detector_id} @ {self.reading_at:%Y-%m-%d %H:%M:%S}"
