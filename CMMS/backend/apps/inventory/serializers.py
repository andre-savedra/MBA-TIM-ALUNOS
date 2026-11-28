"""Serializers do inventário."""

from __future__ import annotations

from rest_framework import serializers

from apps.inventory.models import Asset, Department, PlantUnit, ProductionLine
from apps.inventory.services import asset_code_conflicts


class PlantUnitSerializer(serializers.ModelSerializer):
    is_active = serializers.BooleanField(default=True)
    departments_count = serializers.IntegerField(read_only=True, default=0)

    class Meta:
        model = PlantUnit
        fields = ("id", "name", "code", "is_active", "departments_count", "created_at")
        read_only_fields = ("id", "created_at")

    def validate_code(self, value: str) -> str:
        value = value.strip().upper()
        qs = PlantUnit.objects.filter(code__iexact=value)
        if self.instance:
            qs = qs.exclude(pk=self.instance.pk)
        if qs.exists():
            raise serializers.ValidationError("Já existe uma unidade fabril com este código.")
        return value


class DepartmentSerializer(serializers.ModelSerializer):
    is_active = serializers.BooleanField(default=True)
    plant_unit_name = serializers.CharField(source="plant_unit.name", read_only=True)

    class Meta:
        model = Department
        fields = (
            "id",
            "plant_unit",
            "plant_unit_name",
            "name",
            "code",
            "is_active",
            "created_at",
        )
        read_only_fields = ("id", "created_at")

    def validate(self, attrs):
        unit = attrs.get("plant_unit") or getattr(self.instance, "plant_unit", None)
        code = (attrs.get("code") or getattr(self.instance, "code", "")).strip().upper()
        if unit and code:
            qs = Department.objects.filter(plant_unit=unit, code__iexact=code)
            if self.instance:
                qs = qs.exclude(pk=self.instance.pk)
            if qs.exists():
                raise serializers.ValidationError(
                    {"code": "Já existe um departamento com este código nesta unidade fabril."}
                )
        attrs["code"] = code
        return attrs


class ProductionLineSerializer(serializers.ModelSerializer):
    is_active = serializers.BooleanField(default=True)
    department_name = serializers.CharField(source="department.name", read_only=True)
    plant_unit = serializers.UUIDField(source="department.plant_unit_id", read_only=True)
    plant_unit_name = serializers.CharField(
        source="department.plant_unit.name", read_only=True
    )

    class Meta:
        model = ProductionLine
        fields = (
            "id",
            "department",
            "department_name",
            "plant_unit",
            "plant_unit_name",
            "name",
            "code",
            "is_active",
            "created_at",
        )
        read_only_fields = ("id", "created_at")

    def validate(self, attrs):
        department = attrs.get("department") or getattr(self.instance, "department", None)
        code = (attrs.get("code") or getattr(self.instance, "code", "")).strip().upper()
        if department and code:
            qs = ProductionLine.objects.filter(department=department, code__iexact=code)
            if self.instance:
                qs = qs.exclude(pk=self.instance.pk)
            if qs.exists():
                raise serializers.ValidationError(
                    {"code": "Já existe uma linha com este código neste departamento."}
                )
        attrs["code"] = code
        return attrs


class AssetSerializer(serializers.ModelSerializer):
    line_name = serializers.CharField(source="line.name", read_only=True)
    department_name = serializers.CharField(source="line.department.name", read_only=True)
    plant_unit = serializers.UUIDField(source="line.department.plant_unit_id", read_only=True)
    plant_unit_name = serializers.CharField(
        source="line.department.plant_unit.name", read_only=True
    )
    parent_name = serializers.CharField(source="parent.name", read_only=True, default=None)
    status_display = serializers.CharField(source="get_status_display", read_only=True)
    children_count = serializers.SerializerMethodField()
    full_path = serializers.SerializerMethodField()
    photo_url = serializers.SerializerMethodField()
    has_photo = serializers.SerializerMethodField()

    class Meta:
        model = Asset
        fields = (
            "id",
            "line",
            "line_name",
            "department_name",
            "plant_unit",
            "plant_unit_name",
            "parent",
            "parent_name",
            "name",
            "code",
            "asset_type",
            "status",
            "status_display",
            "is_archived",
            "photo_url",
            "has_photo",
            "depth",
            "path",
            "full_path",
            "children_count",
            "created_at",
            "updated_at",
        )
        read_only_fields = ("id", "depth", "path", "created_at", "updated_at", "is_archived")

    def get_photo_url(self, obj) -> str | None:
        if not obj.photo:
            return None
        url = obj.photo.url
        request = self.context.get("request")
        return request.build_absolute_uri(url) if request is not None else url

    def get_has_photo(self, obj) -> bool:
        return bool(obj.photo)

    def get_children_count(self, obj) -> int:
        return obj.children.count()

    def get_full_path(self, obj) -> str:
        names: list[str] = []
        node = obj
        while node is not None:
            names.append(node.name)
            node = node.parent
        names.reverse()
        return " / ".join(
            [
                obj.line.department.plant_unit.name,
                obj.line.department.name,
                obj.line.name,
                *names,
            ]
        )

    def validate(self, attrs):
        line = attrs.get("line") or getattr(self.instance, "line", None)
        code = (attrs.get("code") or getattr(self.instance, "code", "")).strip()
        parent = attrs.get("parent", getattr(self.instance, "parent", None))

        if line and code and asset_code_conflicts(code, line, getattr(self.instance, "pk", None)):
            raise serializers.ValidationError(
                {"code": "Já existe um ativo com este código nesta unidade fabril."}
            )
        if parent and line and parent.line_id != line.pk:
            raise serializers.ValidationError(
                {"parent": "O ativo pai pertence a outra linha de produção."}
            )
        if parent is not None:
            max_depth = self.context.get("max_depth", 5)
            if parent.depth + 1 > max_depth:
                raise serializers.ValidationError(
                    {"parent": f"O limite de {max_depth} níveis de ativos aninhados foi atingido."}
                )
            if self.instance and parent.path.startswith(self.instance.path):
                raise serializers.ValidationError(
                    {"parent": "Não é possível mover um ativo para dentro de seu descendente."}
                )
        attrs["code"] = code
        return attrs


class AssetAutocompleteSerializer(serializers.ModelSerializer):
    label = serializers.SerializerMethodField()
    path_names = serializers.SerializerMethodField()

    class Meta:
        model = Asset
        fields = ("id", "code", "name", "label", "path_names", "line", "depth")

    def get_label(self, obj) -> str:
        return f"{obj.code} - {obj.name}"

    def get_path_names(self, obj) -> str:
        return AssetSerializer(context=self.context).get_full_path(obj)


class LineAutocompleteSerializer(serializers.ModelSerializer):
    label = serializers.SerializerMethodField()
    plant_unit = serializers.UUIDField(source="department.plant_unit_id", read_only=True)
    plant_unit_name = serializers.CharField(
        source="department.plant_unit.name", read_only=True
    )
    department_name = serializers.CharField(source="department.name", read_only=True)

    class Meta:
        model = ProductionLine
        fields = (
            "id",
            "code",
            "name",
            "label",
            "department",
            "department_name",
            "plant_unit",
            "plant_unit_name",
        )

    def get_label(self, obj) -> str:
        return f"{obj.code} - {obj.name}"


class TreeNodeSerializer(serializers.Serializer):
    """Serializa a árvore de inventário já montada em memória."""

    def to_representation(self, instance):
        return instance
