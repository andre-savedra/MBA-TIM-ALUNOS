"""Integrações: relatórios Power BI, configuração do MCP e auditoria."""

from __future__ import annotations

from django.conf import settings
from django.db import models
from django.utils import timezone


class PowerBiReport(models.Model):
    """Relatório do Power BI incorporado à aplicação."""

    name = models.CharField("nome", max_length=120)
    workspace_id = models.CharField("workspace", max_length=64)
    report_id = models.CharField("relatório", max_length=64)
    allowed_roles = models.JSONField("perfis autorizados", default=list, blank=True)
    is_active = models.BooleanField("ativo", default=True)
    created_at = models.DateTimeField(default=timezone.now)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "relatório Power BI"
        verbose_name_plural = "relatórios Power BI"
        ordering = ["name"]

    def __str__(self) -> str:
        return self.name

    def allows(self, role: str) -> bool:
        return not self.allowed_roles or role in self.allowed_roles


class MqttSettings(models.Model):
    """Configuração única da conexão MQTT (singleton), editável pelo ADMIN."""

    enabled = models.BooleanField("habilitado", default=False)
    broker_url = models.CharField(
        "URL do broker",
        max_length=200,
        blank=True,
        help_text="Ex.: ws://20.25.177.183:80/mqtt, wss://host:443/mqtt ou mqtt://host:1883",
    )
    username = models.CharField("usuário", max_length=120, blank=True)
    password = models.CharField("senha", max_length=200, blank=True)
    topic_filter = models.CharField("filtro de tópicos", max_length=200, default="#")
    qos = models.PositiveSmallIntegerField(
        "QoS", default=0, choices=[(0, "0 — no máximo uma vez"), (1, "1 — ao menos uma vez"),
                                   (2, "2 — exatamente uma vez")]
    )
    last_error = models.TextField("último erro", blank=True)
    last_connected_at = models.DateTimeField("conectado em", null=True, blank=True)
    last_message_at = models.DateTimeField("última mensagem", null=True, blank=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "configuração MQTT"
        verbose_name_plural = "configuração MQTT"

    def __str__(self) -> str:
        state = "habilitado" if self.enabled else "desabilitado"
        return f"MQTT {state} ({self.broker_url or 'sem URL'})"

    @classmethod
    def load(cls) -> MqttSettings:
        obj, _ = cls.objects.get_or_create(pk=1)
        return obj

    @property
    def has_password(self) -> bool:
        return bool(self.password)

    @property
    def connection_status(self) -> str:
        if not self.enabled:
            return "desabilitado"
        if self.last_error:
            return "erro"
        if self.last_connected_at:
            return "conectado"
        return "conectando"


class McpSettings(models.Model):
    """Configuração única do servidor MCP (singleton)."""

    enabled = models.BooleanField("habilitado", default=settings.MCP_DEFAULT_ENABLED)
    write_enabled = models.BooleanField("permite escrita", default=False)
    service_user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="mcp_settings",
        verbose_name="usuário de serviço",
    )
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "configuração do MCP"
        verbose_name_plural = "configuração do MCP"

    def __str__(self) -> str:
        return "MCP habilitado" if self.enabled else "MCP desabilitado"

    @classmethod
    def load(cls) -> McpSettings:
        obj, _ = cls.objects.get_or_create(pk=1)
        return obj


class McpAuditLog(models.Model):
    """Registro de cada chamada MCP, sem credenciais."""

    tool = models.CharField("ferramenta", max_length=64)
    params = models.JSONField("parâmetros", default=dict, blank=True)
    service_user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True
    )
    success = models.BooleanField("sucesso", default=True)
    detail = models.TextField("detalhe", blank=True)
    created_at = models.DateTimeField(default=timezone.now)

    class Meta:
        verbose_name = "registro de auditoria MCP"
        verbose_name_plural = "registros de auditoria MCP"
        ordering = ["-created_at"]
        indexes = [models.Index(fields=["tool", "created_at"])]
