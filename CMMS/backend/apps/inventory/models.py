from __future__ import annotations

import uuid

from django.core.exceptions import ValidationError
from django.db import models, transaction
from django.db.models import Max, Value
from django.db.models.functions import Replace

MAX_ASSET_DEPTH = 5


class ArchivableQuerySet(models.QuerySet):
    def active(self):
        return self.filter(is_archived=False)


class PlantUnit(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    name = models.CharField(max_length=150)
    code = models.CharField(max_length=40, unique=True)
    address = models.CharField(max_length=255, blank=True)
    is_archived = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    objects = ArchivableQuerySet.as_manager()

    class Meta:
        ordering = ["name"]
        verbose_name = "unidade fabril"
        verbose_name_plural = "unidades fabris"

    def __str__(self) -> str:
        return f"{self.code} - {self.name}"

    def delete(self, *args, **kwargs):  # noqa: ANN002, ANN003
        from apps.inventory.services import assert_node_deletable

        assert_node_deletable("plant_unit", self)
        return super().delete(*args, **kwargs)


class Department(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    plant_unit = models.ForeignKey(PlantUnit, on_delete=models.PROTECT, related_name="departments")
    name = models.CharField(max_length=150)
    code = models.CharField(max_length=40)
    is_archived = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    objects = ArchivableQuerySet.as_manager()

    class Meta:
        ordering = ["name"]
        constraints = [
            models.UniqueConstraint(fields=["plant_unit", "code"], name="uniq_department_code_unit")
        ]
        verbose_name = "departamento"
        verbose_name_plural = "departamentos"

    def __str__(self) -> str:
        return f"{self.code} - {self.name}"

    def delete(self, *args, **kwargs):  # noqa: ANN002, ANN003
        from apps.inventory.services import assert_node_deletable

        assert_node_deletable("department", self)
        return super().delete(*args, **kwargs)


class ProductionLine(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    department = models.ForeignKey(
        Department, on_delete=models.PROTECT, related_name="production_lines"
    )
    name = models.CharField(max_length=150)
    code = models.CharField(max_length=40)
    is_archived = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    objects = ArchivableQuerySet.as_manager()

    class Meta:
        ordering = ["name"]
        constraints = [
            models.UniqueConstraint(
                fields=["department", "code"], name="uniq_production_line_code_department"
            )
        ]
        verbose_name = "linha de produção"
        verbose_name_plural = "linhas de produção"

    def __str__(self) -> str:
        return f"{self.code} - {self.name}"

    @property
    def plant_unit(self) -> PlantUnit:
        return self.department.plant_unit

    def delete(self, *args, **kwargs):  # noqa: ANN002, ANN003
        from apps.inventory.services import assert_node_deletable

        assert_node_deletable("line", self)
        return super().delete(*args, **kwargs)


class Asset(models.Model):
    class Status(models.TextChoices):
        OPERANDO = "operando", "Operando"
        PARADO = "parado", "Parado"
        EM_MANUTENCAO = "em_manutencao", "Em manutenção"
        DESATIVADO = "desativado", "Desativado"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    name = models.CharField(max_length=150)
    code = models.CharField(max_length=60)
    asset_type = models.CharField(max_length=80, blank=True, default="equipamento")
    operational_status = models.CharField(
        max_length=24, choices=Status.choices, default=Status.OPERANDO
    )
    plant_unit = models.ForeignKey(PlantUnit, on_delete=models.PROTECT, related_name="assets")
    department = models.ForeignKey(Department, on_delete=models.PROTECT, related_name="assets")
    line = models.ForeignKey(ProductionLine, on_delete=models.PROTECT, related_name="assets")
    parent = models.ForeignKey(
        "self", on_delete=models.PROTECT, null=True, blank=True, related_name="children"
    )
    depth = models.PositiveSmallIntegerField(default=1, editable=False)
    path = models.CharField(max_length=512, editable=False, db_index=True)
    is_archived = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    objects = ArchivableQuerySet.as_manager()

    class Meta:
        ordering = ["path"]
        constraints = [
            models.UniqueConstraint(
                fields=["plant_unit", "code"], name="uniq_asset_code_plant_unit"
            )
        ]
        verbose_name = "ativo"
        verbose_name_plural = "ativos"

    def __str__(self) -> str:
        return f"{self.code} - {self.name}"

    def _resolve_hierarchy(self) -> None:
        if self.parent_id:
            if self.parent_id == self.pk:
                raise ValidationError("Um ativo não pode ser pai de si mesmo.")
            parent = self.parent
            if parent.is_archived:
                raise ValidationError("O ativo pai está arquivado.")
            self.plant_unit_id = parent.plant_unit_id
            self.department_id = parent.department_id
            self.line_id = parent.line_id
            self.depth = parent.depth + 1
            self.path = f"{parent.path}{self.id}/"
        else:
            if not self.line_id:
                raise ValidationError("Informe a linha de produção do ativo.")
            self.department_id = self.line.department_id
            self.plant_unit_id = self.line.department.plant_unit_id
            self.depth = 1
            self.path = f"/{self.plant_unit_id}/{self.line_id}/{self.id}/"
        if self.depth > MAX_ASSET_DEPTH:
            raise ValidationError(f"O limite de {MAX_ASSET_DEPTH} níveis de ativos foi atingido.")

    def _validate_no_cycle(self) -> None:
        if not self.parent_id:
            return
        current = self.parent
        visited = set()
        while current is not None:
            if current.pk == self.pk:
                raise ValidationError("Movimentação inválida: ciclo na hierarquia de ativos.")
            if current.pk in visited:
                break
            visited.add(current.pk)
            current = current.parent

    def save(self, *args, **kwargs):  # noqa: ANN002, ANN003
        old_path = None
        old_depth = None
        if self.pk and not self._state.adding:
            stored = Asset.objects.filter(pk=self.pk).only("path", "depth").first()
            if stored:
                old_path, old_depth = stored.path, stored.depth
        self._validate_no_cycle()
        self._resolve_hierarchy()
        with transaction.atomic():
            if old_path and old_path != self.path:
                # Garante que a subárvore inteira caiba no limite de níveis.
                subtree_max = (
                    Asset.objects.filter(path__startswith=old_path).aggregate(m=Max("depth"))["m"]
                    or old_depth
                )
                height = subtree_max - old_depth
                if self.depth + height > MAX_ASSET_DEPTH:
                    raise ValidationError(
                        f"Movimentação excede o limite de {MAX_ASSET_DEPTH} níveis."
                    )
            super().save(*args, **kwargs)
            if old_path and old_path != self.path:
                delta = self.depth - (old_depth or self.depth)
                Asset.objects.filter(path__startswith=old_path).exclude(pk=self.pk).update(
                    path=Replace("path", Value(old_path), Value(self.path)),
                    depth=models.F("depth") + delta,
                    line_id=self.line_id,
                    department_id=self.department_id,
                    plant_unit_id=self.plant_unit_id,
                )
        # Mantém auto-relacionamento em memória coerente.
        if self.parent_id:
            self.parent.refresh_from_db(fields=["path", "depth"])

    def delete(self, *args, **kwargs):  # noqa: ANN002, ANN003
        from apps.inventory.services import assert_node_deletable

        assert_node_deletable("asset", self)
        return super().delete(*args, **kwargs)

    @property
    def hierarchy_label(self) -> str:
        chain = [self.plant_unit.name, self.department.name, self.line.name]
        ancestors = []
        node = self.parent
        while node is not None:
            ancestors.append(node.name)
            node = node.parent
        chain.extend(reversed(ancestors))
        chain.append(self.name)
        return " / ".join(chain)
