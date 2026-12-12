from __future__ import annotations

import uuid
from datetime import timedelta

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models
from django.utils import timezone

from apps.inventory.models import Asset
from apps.telemetry.crypto import decrypt_secret, encrypt_secret


class TelemetrySource(models.Model):
    """Conexão IIoT de um ativo: tópico MQTT e variáveis esperadas."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    asset = models.OneToOneField(Asset, on_delete=models.CASCADE, related_name="telemetry_source")
    topic = models.CharField(max_length=255, unique=True)
    expected_variables = models.JSONField(default=list, blank=True)
    inactivity_limit_minutes = models.PositiveIntegerField(
        default=getattr(settings, "TELEMETRY_DEFAULT_INACTIVITY_MINUTES", 30)
    )
    is_active = models.BooleanField(default=True)
    description = models.CharField(max_length=255, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["asset__path"]
        verbose_name = "fonte de telemetria"
        verbose_name_plural = "fontes de telemetria"

    def __str__(self) -> str:
        return f"{self.asset.name} ({self.topic})"

    def is_connected(self, last_message_at=None, now=None) -> bool:  # noqa: ANN001
        if not self.is_active:
            return False
        if last_message_at is None:
            last_message_at = (
                self.messages.order_by("-received_at").values_list("received_at", flat=True).first()
            )
        if last_message_at is None:
            return False
        now = now or timezone.now()
        return now - last_message_at <= timedelta(minutes=self.inactivity_limit_minutes)


class TelemetryMessage(models.Model):
    class Status(models.TextChoices):
        ACCEPTED = "accepted", "Aceita"
        REJECTED = "rejected", "Rejeitada"
        UNLINKED = "unlinked", "Não vinculada"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    source = models.ForeignKey(
        TelemetrySource,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="messages",
    )
    topic = models.CharField(max_length=255)
    received_at = models.DateTimeField(default=timezone.now, db_index=True)
    payload = models.JSONField(null=True, blank=True)
    raw_payload = models.TextField(blank=True)
    status = models.CharField(
        max_length=16, choices=Status.choices, default=Status.ACCEPTED, db_index=True
    )
    error = models.CharField(max_length=255, blank=True)

    class Meta:
        ordering = ["-received_at"]
        indexes = [
            models.Index(fields=["source", "received_at"], name="telemetry_source_received_idx"),
            models.Index(fields=["topic", "received_at"], name="telemetry_topic_received_idx"),
        ]
        verbose_name = "mensagem de telemetria"
        verbose_name_plural = "mensagens de telemetria"

    def __str__(self) -> str:
        return f"{self.topic} @ {self.received_at:%Y-%m-%d %H:%M:%S}"


class MqttBrokerConfig(models.Model):
    """Configuração única do broker MQTT, editável pelo ADMIN no frontend.

    A senha é persistida criptografada e nunca é devolvida pela API.
    """

    id = models.PositiveSmallIntegerField(primary_key=True, default=1, editable=False)
    enabled = models.BooleanField(default=False)
    url = models.CharField(
        max_length=255,
        blank=True,
        help_text="Ex.: ws://host:80/mqtt, wss://host/mqtt, mqtt://host:1883",
    )
    username = models.CharField(max_length=150, blank=True)
    password_encrypted = models.TextField(blank=True)
    client_id = models.CharField(max_length=120, blank=True, default="cmms-senai-web")
    keepalive = models.PositiveIntegerField(default=60)
    qos = models.PositiveSmallIntegerField(
        default=0,
        choices=[
            (0, "0 - no máximo uma vez"),
            (1, "1 - ao menos uma vez"),
            (2, "2 - exatamente uma vez"),
        ],
    )
    extra_topics = models.JSONField(default=list, blank=True)
    verify_tls = models.BooleanField(default=True)
    is_connected = models.BooleanField(default=False)
    last_connected_at = models.DateTimeField(null=True, blank=True)
    last_disconnected_at = models.DateTimeField(null=True, blank=True)
    last_error = models.CharField(max_length=500, blank=True)
    last_message_at = models.DateTimeField(null=True, blank=True)
    updated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="mqtt_configs_updated",
    )
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "configuração do broker MQTT"
        verbose_name_plural = "configurações do broker MQTT"

    def __str__(self) -> str:
        state = "habilitado" if self.enabled else "desabilitado"
        return f"Broker MQTT {state}"

    @classmethod
    def get_solo(cls) -> MqttBrokerConfig:
        obj, _ = cls.objects.get_or_create(pk=1)
        return obj

    @property
    def has_password(self) -> bool:
        return bool(self.password_encrypted)

    @property
    def password(self) -> str:
        if not self.password_encrypted:
            return ""
        try:
            return decrypt_secret(self.password_encrypted)
        except ValueError:
            return ""

    @password.setter
    def password(self, value: str | None) -> None:
        self.password_encrypted = encrypt_secret(value) if value else ""

    @property
    def topic_count(self) -> int:
        return len([topic for topic in (self.extra_topics or []) if topic])

    def clean(self) -> None:
        from apps.telemetry.mqtt_manager import parse_broker_url

        if not self.enabled:
            return
        if not self.url:
            raise ValidationError({"url": "Informe a URL do broker MQTT."})
        try:
            parse_broker_url(self.url)
        except ValueError as exc:
            raise ValidationError({"url": str(exc)}) from exc
        if not isinstance(self.extra_topics, list) or not all(
            isinstance(topic, str) for topic in self.extra_topics
        ):
            raise ValidationError({"extra_topics": "Informe uma lista de tópicos MQTT."})
