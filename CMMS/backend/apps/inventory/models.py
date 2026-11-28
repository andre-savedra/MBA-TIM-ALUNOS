"""Hierarquia fabril: unidades, departamentos, linhas e ativos aninhados."""

from __future__ import annotations

import uuid

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models
from django.utils import timezone


class TimeStampedModel(models.Model):
    created_at = models.DateTimeField(default=timezone.now, editable=False)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        abstract = True


class PlantUnit(TimeStampedModel):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    name = models.CharField("nome", max_length=120)
    code = models.CharField("código", max_length=32, unique=True)
    is_active = models.BooleanField("ativa", default=True)

    class Meta:
        verbose_name = "unidade fabril"
        verbose_name_plural = "unidades fabris"
        ordering = ["name"]

    def __str__(self) -> str:
        return f"{self.code} - {self.name}"


class Department(TimeStampedModel):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    plant_unit = models.ForeignKey(
        PlantUnit, on_delete=models.PROTECT, related_name="departments"
    )
    name = models.CharField("nome", max_length=120)
    code = models.CharField("código", max_length=32)
    is_active = models.BooleanField("ativo", default=True)

    class Meta:
        verbose_name = "departamento"
        verbose_name_plural = "departamentos"
        ordering = ["name"]
        constraints = [
            models.UniqueConstraint(
                fields=["plant_unit", "code"], name="uniq_department_code_per_unit"
            )
        ]

    def __str__(self) -> str:
        return f"{self.code} - {self.name}"


class ProductionLine(TimeStampedModel):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    department = models.ForeignKey(
        Department, on_delete=models.PROTECT, related_name="lines"
    )
    name = models.CharField("nome", max_length=120)
    code = models.CharField("código", max_length=32)
    is_active = models.BooleanField("ativa", default=True)

    class Meta:
        verbose_name = "linha de produção"
        verbose_name_plural = "linhas de produção"
        ordering = ["name"]
        constraints = [
            models.UniqueConstraint(
                fields=["department", "code"], name="uniq_line_code_per_department"
            )
        ]

    def __str__(self) -> str:
        return f"{self.code} - {self.name}"

    @property
    def path(self) -> str:
        """Prefixo de caminho usado pelos ativos desta linha."""
        return f"/{self.department.plant_unit_id}/{self.department_id}/{self.id}/"

    @property
    def plant_unit(self) -> PlantUnit:
        return self.department.plant_unit


class AssetStatus(models.TextChoices):
    OPERANDO = "operando", "Operando"
    PARADO = "parado", "Parado"
    EM_MANUTENCAO = "em_manutencao", "Em manutenção"


class Asset(TimeStampedModel):
    """Ativo industrial com até cinco níveis de aninhamento."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    line = models.ForeignKey(
        ProductionLine, on_delete=models.PROTECT, related_name="assets"
    )
    parent = models.ForeignKey(
        "self",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="children",
    )
    name = models.CharField("nome", max_length=160)
    code = models.CharField("código de patrimônio", max_length=48)
    asset_type = models.CharField("tipo", max_length=80, blank=True)
    status = models.CharField(
        "situação", max_length=20, choices=AssetStatus.choices, default=AssetStatus.OPERANDO
    )
    is_archived = models.BooleanField("arquivado", default=False)
    photo = models.ImageField(
        "foto", upload_to="assets/%Y/%m/", null=True, blank=True
    )
    depth = models.PositiveSmallIntegerField("nível", default=1, editable=False)
    path = models.CharField("caminho", max_length=255, editable=False, default="", db_index=True)

    class Meta:
        verbose_name = "ativo"
        verbose_name_plural = "ativos"
        ordering = ["path"]
        constraints = [
            models.UniqueConstraint(fields=["line", "parent", "code"], name="uniq_asset_code_per_parent")
        ]
        indexes = [models.Index(fields=["line", "is_archived"])]

    def __str__(self) -> str:
        return f"{self.code} - {self.name}"

    @property
    def plant_unit(self) -> PlantUnit:
        return self.line.department.plant_unit

    @property
    def max_depth(self) -> int:
        return settings.INVENTORY_MAX_ASSET_DEPTH

    def compute_depth_and_path(self) -> tuple[int, str]:
        if self.parent_id:
            return self.parent.depth + 1, f"{self.parent.path}{self.id}/"
        return 1, f"{self.line.path}{self.id}/"

    def clean(self):
        if self.parent_id and self.parent_id == self.id:
            raise ValidationError("Um ativo não pode ser pai de si mesmo.")
        if self.parent_id and self.parent.line_id != self.line_id:
            raise ValidationError("O ativo pai pertence a outra linha de produção.")
        depth, _ = self.compute_depth_and_path()
        if depth > self.max_depth:
            raise ValidationError(
                f"O limite de {self.max_depth} níveis de ativos aninhados foi atingido."
            )

    def save(self, *args, **kwargs):
        self.depth, self.path = self.compute_depth_and_path()
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        if self.children.exists():
            raise ValidationError(
                "Não é possível excluir um ativo que possui subativos. Arquive-o."
            )
        if getattr(self, "orders", None) is not None and self.orders.exists():
            raise ValidationError(
                "Não é possível excluir um ativo com ordens de manutenção vinculadas."
            )
        return super().delete(*args, **kwargs)
