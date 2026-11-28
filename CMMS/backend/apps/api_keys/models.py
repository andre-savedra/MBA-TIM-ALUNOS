"""Modelos de chaves de API para sistemas terceiros."""

from __future__ import annotations

import hashlib
import secrets

from django.conf import settings
from django.db import models
from django.utils import timezone

SCOPES: dict[str, str] = {
    "inventory:read": "Consultar inventário",
    "inventory:write": "Alterar inventário",
    "orders:read": "Consultar ordens",
    "orders:write": "Criar e atualizar ordens",
    "telemetry:read": "Consultar telemetria",
    "telemetry:write": "Configurar telemetria",
    "dashboard:read": "Consultar indicadores",
}


def hash_key(raw_key: str) -> str:
    return hashlib.sha256(raw_key.encode("utf-8")).hexdigest()


def generate_key() -> tuple[str, str, str]:
    """Devolve (prefixo, valor_completo, hash). O valor só é exibido uma vez."""
    prefix = "ck_" + secrets.token_hex(4)
    raw = f"{prefix}.{secrets.token_urlsafe(32)}"
    return prefix, raw, hash_key(raw)


class ApiKey(models.Model):
    name = models.CharField("nome", max_length=120)
    prefix = models.CharField("prefixo", max_length=16, unique=True)
    key_hash = models.CharField(max_length=64, unique=True)
    scopes = models.JSONField("escopos", default=list)
    service_user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="api_keys",
        verbose_name="usuário de serviço",
    )
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="created_api_keys",
    )
    expires_at = models.DateTimeField("expira em", null=True, blank=True)
    revoked_at = models.DateTimeField("revogada em", null=True, blank=True)
    last_used_at = models.DateTimeField("último uso", null=True, blank=True)
    created_at = models.DateTimeField(default=timezone.now)

    class Meta:
        verbose_name = "chave de API"
        verbose_name_plural = "chaves de API"
        ordering = ["-created_at"]

    def __str__(self) -> str:
        return f"{self.name} ({self.prefix})"

    @property
    def is_revoked(self) -> bool:
        return self.revoked_at is not None

    @property
    def is_expired(self) -> bool:
        return self.expires_at is not None and self.expires_at <= timezone.now()

    @property
    def is_active(self) -> bool:
        return not self.is_revoked and not self.is_expired


class ApiKeyEvent(models.Model):
    """Auditoria de criação, alteração e revogação de chaves."""

    ACTIONS = [
        ("created", "Criada"),
        ("updated", "Alterada"),
        ("revoked", "Revogada"),
    ]

    api_key = models.ForeignKey(ApiKey, on_delete=models.CASCADE, related_name="events")
    action = models.CharField(max_length=16, choices=ACTIONS)
    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True
    )
    detail = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(default=timezone.now)

    class Meta:
        verbose_name = "evento de chave de API"
        verbose_name_plural = "eventos de chave de API"
        ordering = ["-created_at"]
