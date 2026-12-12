from __future__ import annotations

import hashlib
import secrets
import uuid

from django.conf import settings
from django.db import models
from django.utils import timezone

VALID_SCOPES = {
    "orders:read": "Consultar ordens de manutenção",
    "orders:write": "Criar e movimentar ordens",
    "inventory:read": "Consultar inventário",
    "inventory:write": "Gerenciar inventário",
    "telemetry:read": "Consultar telemetria",
    "telemetry:write": "Gerenciar fontes de telemetria",
    "dashboard:read": "Consultar indicadores",
    "reports:read": "Consultar relatórios Power BI",
    "ml:edge": "Detector edge: enviar status e anomalias",
}


def hash_key(raw: str) -> str:
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


class ApiKey(models.Model):
    """Chave de API: apenas o hash é persistido, o valor aparece uma vez."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    name = models.CharField(max_length=120)
    prefix = models.CharField(max_length=16, db_index=True)
    suffix = models.CharField(max_length=8, default="")
    key_hash = models.CharField(max_length=64, unique=True, db_index=True)
    scopes = models.JSONField(default=list)
    service_user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="api_keys",
    )
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="created_api_keys",
    )
    expires_at = models.DateTimeField(null=True, blank=True)
    revoked_at = models.DateTimeField(null=True, blank=True)
    revoked_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="revoked_api_keys",
    )
    last_used_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        verbose_name = "chave de API"
        verbose_name_plural = "chaves de API"

    def __str__(self) -> str:
        return f"{self.name} ({self.prefix}...)"

    @classmethod
    def generate(cls, **kwargs) -> tuple[ApiKey, str]:
        raw = f"{secrets.token_urlsafe(32)}"
        prefix = raw[: settings.API_KEY_PREFIX_LENGTH]
        key = cls(prefix=prefix, suffix=raw[-4:], key_hash=hash_key(raw), **kwargs)
        key.full_clean(exclude=["key_hash"])
        key.save()
        return key, raw

    @property
    def is_revoked(self) -> bool:
        return self.revoked_at is not None

    @property
    def is_expired(self) -> bool:
        return self.expires_at is not None and self.expires_at <= timezone.now()

    @property
    def is_valid(self) -> bool:
        return not self.is_revoked and not self.is_expired and self.service_user.is_active

    def has_scope(self, scope: str) -> bool:
        return scope in (self.scopes or [])

    def mask(self) -> str:
        return f"{self.prefix}••••{self.suffix}"


class ApiKeyAuditLog(models.Model):
    class Action(models.TextChoices):
        CREATED = "created", "Criada"
        REVOKED = "revoked", "Revogada"
        SCOPE_CHANGED = "scope_changed", "Escopo alterado"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    api_key = models.ForeignKey(ApiKey, on_delete=models.CASCADE, related_name="audit_logs")
    action = models.CharField(max_length=32, choices=Action.choices)
    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True
    )
    detail = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        verbose_name = "auditoria de chave de API"
        verbose_name_plural = "auditorias de chaves de API"
