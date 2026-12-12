from __future__ import annotations

from django.core.exceptions import ValidationError as DjangoValidationError
from rest_framework import serializers

from apps.inventory.models import MAX_ASSET_DEPTH, Asset, Department, PlantUnit, ProductionLine
from apps.inventory.services import asset_hierarchy_payload, move_asset


class PlantUnitSerializer(serializers.ModelSerializer):
    departments_count = serializers.IntegerField(source="departments.count", read_only=True)
    assets_count = serializers.IntegerField(source="assets.count", read_only=True)

    class Meta:
        model = PlantUnit
        fields = (
            "id",
            "name",
            "code",
            "address",
            "is_archived",
            "departments_count",
            "assets_count",
            "created_at",
        )
        read_only_fields = ("id", "created_at")

    def validate_code(self, value: str) -> str:
        value = value.strip()
        qs = PlantUnit.objects.filter(code__iexact=value)
        if self.instance:
            qs = qs.exclude(pk=self.instance.pk)
        if qs.exists():
            raise serializers.ValidationError("Já existe uma unidade fabril com este código.")
        return value


class DepartmentSerializer(serializers.ModelSerializer):
    plant_unit_name = serializers.CharField(source="plant_unit.name", read_only=True)
    plant_unit_code = serializers.CharField(source="plant_unit.code", read_only=True)
    lines_count = serializers.IntegerField(source="production_lines.count", read_only=True)

    class Meta:
        model = Department
        validators: list = []
        fields = (
            "id",
            "name",
            "code",
            "plant_unit",
            "plant_unit_name",
            "plant_unit_code",
            "is_archived",
            "lines_count",
            "created_at",
        )
        read_only_fields = ("id", "created_at")

    def validate(self, attrs):
        unit = attrs.get("plant_unit") or getattr(self.instance, "plant_unit", None)
        code = attrs.get("code") or getattr(self.instance, "code", "")
        if unit and code:
            qs = Department.objects.filter(plant_unit=unit, code__iexact=code)
            if self.instance:
                qs = qs.exclude(pk=self.instance.pk)
            if qs.exists():
                raise serializers.ValidationError(
                    {"code": "Já existe um departamento com este código nesta unidade fabril."}
                )
        return attrs


class ProductionLineSerializer(serializers.ModelSerializer):
    department_name = serializers.CharField(source="department.name", read_only=True)
    plant_unit = serializers.UUIDField(source="department.plant_unit_id", read_only=True)
    plant_unit_name = serializers.CharField(source="department.plant_unit.name", read_only=True)
    assets_count = serializers.IntegerField(source="assets.count", read_only=True)

    class Meta:
        model = ProductionLine
        validators: list = []
        fields = (
            "id",
            "name",
            "code",
            "department",
            "department_name",
            "plant_unit",
            "plant_unit_name",
            "is_archived",
            "assets_count",
            "created_at",
        )
        read_only_fields = ("id", "created_at")

    def validate(self, attrs):
        department = attrs.get("department") or getattr(self.instance, "department", None)
        code = attrs.get("code") or getattr(self.instance, "code", "")
        if department and code:
            qs = ProductionLine.objects.filter(department=department, code__iexact=code)
            if self.instance:
                qs = qs.exclude(pk=self.instance.pk)
            if qs.exists():
                raise serializers.ValidationError(
                    {"code": "Já existe uma linha com este código neste departamento."}
                )
        return attrs


class AssetSerializer(serializers.ModelSerializer):
    plant_unit_name = serializers.CharField(source="plant_unit.name", read_only=True)
    department_name = serializers.CharField(source="department.name", read_only=True)
    line_name = serializers.CharField(source="line.name", read_only=True)
    line_code = serializers.CharField(source="line.code", read_only=True)
    parent_name = serializers.CharField(source="parent.name", read_only=True)
    children_count = serializers.IntegerField(source="children.count", read_only=True)
    hierarchy = serializers.SerializerMethodField()
    operational_status_display = serializers.CharField(
        source="get_operational_status_display", read_only=True
    )
    parent = serializers.PrimaryKeyRelatedField(
        queryset=Asset.objects.filter(is_archived=False), required=False, allow_null=True
    )
    line = serializers.PrimaryKeyRelatedField(
        queryset=ProductionLine.objects.all(), required=False, allow_null=True
    )

    class Meta:
        model = Asset
        validators: list = []
        fields = (
            "id",
            "name",
            "code",
            "asset_type",
            "operational_status",
            "operational_status_display",
            "plant_unit",
            "plant_unit_name",
            "department",
            "department_name",
            "line",
            "line_name",
            "line_code",
            "parent",
            "parent_name",
            "depth",
            "path",
            "is_archived",
            "children_count",
            "hierarchy",
            "created_at",
        )
        read_only_fields = (
            "id",
            "plant_unit",
            "department",
            "depth",
            "path",
            "is_archived",
            "created_at",
        )

    def get_hierarchy(self, obj: Asset) -> dict:
        return asset_hierarchy_payload(obj)

    def validate(self, attrs):
        parent = attrs.get("parent", getattr(self.instance, "parent", None))
        line = attrs.get("line", getattr(self.instance, "line", None))
        if parent is None and line is None:
            raise serializers.ValidationError({"line": "Informe a linha de produção do ativo."})
        if parent is not None:
            if parent.is_archived:
                raise serializers.ValidationError({"parent": "O ativo pai está arquivado."})
            if self.instance and parent.path.startswith(self.instance.path):
                raise serializers.ValidationError(
                    {"parent": "Movimentação inválida: ciclo na hierarquia de ativos."}
                )
            if parent.depth >= MAX_ASSET_DEPTH:
                raise serializers.ValidationError(
                    {"parent": f"O limite de {MAX_ASSET_DEPTH} níveis de ativos foi atingido."}
                )
        code = attrs.get("code") or getattr(self.instance, "code", "")
        unit = (
            parent.plant_unit
            if parent is not None
            else (line.department.plant_unit if line is not None else None)
        )
        if unit and code:
            qs = Asset.objects.filter(plant_unit=unit, code__iexact=code)
            if self.instance:
                qs = qs.exclude(pk=self.instance.pk)
            if qs.exists():
                raise serializers.ValidationError(
                    {"code": "Já existe um ativo com este código de patrimônio nesta unidade."}
                )
        return attrs

    def create(self, validated_data):
        asset = Asset(**validated_data)
        try:
            asset.save()
        except DjangoValidationError as exc:
            raise serializers.ValidationError(
                exc.messages if hasattr(exc, "messages") else [str(exc)]
            ) from exc
        return asset

    def update(self, instance, validated_data):
        parent = validated_data.pop("parent", instance.parent)
        line = validated_data.pop("line", instance.line)
        for field, value in validated_data.items():
            setattr(instance, field, value)
        try:
            return move_asset(instance, parent, line)
        except DjangoValidationError as exc:
            raise serializers.ValidationError(
                exc.messages if hasattr(exc, "messages") else [str(exc)]
            ) from exc


class AssetAutocompleteSerializer(serializers.ModelSerializer):
    hierarchy = serializers.SerializerMethodField()
    label = serializers.CharField(source="hierarchy_label", read_only=True)

    class Meta:
        model = Asset
        validators: list = []
        fields = (
            "id",
            "name",
            "code",
            "path",
            "depth",
            "operational_status",
            "hierarchy",
            "label",
        )

    def get_hierarchy(self, obj: Asset) -> dict:
        return asset_hierarchy_payload(obj)


class LineAutocompleteSerializer(serializers.ModelSerializer):
    plant_unit = serializers.UUIDField(source="department.plant_unit_id", read_only=True)
    plant_unit_name = serializers.CharField(source="department.plant_unit.name", read_only=True)
    department_name = serializers.CharField(source="department.name", read_only=True)
    label = serializers.SerializerMethodField()

    class Meta:
        model = ProductionLine
        validators: list = []
        fields = (
            "id",
            "name",
            "code",
            "department",
            "department_name",
            "plant_unit",
            "plant_unit_name",
            "label",
        )

    def get_label(self, obj: ProductionLine) -> str:
        return f"{obj.department.plant_unit.name} / {obj.department.name} / {obj.name}"
