from __future__ import annotations

import uuid

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models

ROLE_VALUES = {"admin", "manutencao", "operador", "analista_manutencao"}


class PowerBiReport(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    name = models.CharField(max_length=150)
    workspace_id = models.CharField(max_length=64)
    report_id = models.CharField(max_length=64)
    authorized_roles = models.JSONField(default=list)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["name"]
        verbose_name = "relatório Power BI"
        verbose_name_plural = "relatórios Power BI"

    def __str__(self) -> str:
        return self.name

    def clean(self) -> None:
        invalid = set(self.authorized_roles or []) - ROLE_VALUES
        if invalid:
            raise ValidationError({"authorized_roles": f"Perfis inválidos: {sorted(invalid)}"})

    def is_visible_to(self, role: str) -> bool:
        return self.is_active and role in (self.authorized_roles or [])


class McpSettings(models.Model):
    """Configuração única do servidor MCP, controlada pelo ADMIN."""

    id = models.PositiveSmallIntegerField(primary_key=True, default=1, editable=False)
    enabled = models.BooleanField(default=False)
    write_enabled = models.BooleanField(default=False)
    service_user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="mcp_settings",
    )
    updated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="mcp_settings_updated",
    )
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "configuração MCP"
        verbose_name_plural = "configurações MCP"

    def __str__(self) -> str:
        state = "habilitado" if self.enabled else "desabilitado"
        return f"MCP {state}"

    @classmethod
    def get_solo(cls) -> McpSettings:
        obj, _ = cls.objects.get_or_create(pk=1)
        return obj

    def clean(self) -> None:
        if self.enabled:
            if not self.service_user_id:
                raise ValidationError(
                    {"service_user": "Configure um usuário de serviço antes de habilitar o MCP."}
                )
            if not self.service_user.is_active:
                raise ValidationError({"service_user": "O usuário de serviço está inativo."})
            if not self.service_user.is_service_account:
                raise ValidationError(
                    {"service_user": "O usuário informado não é um usuário de serviço dedicado."}
                )


class McpAuditLog(models.Model):
    class Result(models.TextChoices):
        SUCCESS = "success", "Sucesso"
        DENIED = "denied", "Negado"
        ERROR = "error", "Erro"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    tool = models.CharField(max_length=80, db_index=True)
    params = models.JSONField(default=dict, blank=True)
    service_user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="mcp_audit_logs",
    )
    result = models.CharField(max_length=16, choices=Result.choices, db_index=True)
    detail = models.TextField(blank=True)
    duration_ms = models.PositiveIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ["-created_at"]
        verbose_name = "auditoria MCP"
        verbose_name_plural = "auditorias MCP"
