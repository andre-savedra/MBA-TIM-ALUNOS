from __future__ import annotations

from django.contrib.auth import get_user_model
from rest_framework import serializers

from apps.inventory.models import Asset
from apps.maintenance.models import MaintenanceOrder, OrderEvent

User = get_user_model()


class AssetSummarySerializer(serializers.ModelSerializer):
    plant_unit_name = serializers.CharField(source="plant_unit.name", read_only=True)
    line_name = serializers.CharField(source="line.name", read_only=True)
    department_name = serializers.CharField(source="department.name", read_only=True)

    class Meta:
        model = Asset
        fields = (
            "id",
            "name",
            "code",
            "path",
            "plant_unit",
            "plant_unit_name",
            "department_name",
            "line",
            "line_name",
            "operational_status",
        )


class OrderEventSerializer(serializers.ModelSerializer):
    actor_name = serializers.CharField(source="actor.display_name", read_only=True, default="")

    class Meta:
        model = OrderEvent
        fields = (
            "id",
            "event_type",
            "from_status",
            "to_status",
            "actor",
            "actor_name",
            "note",
            "metadata",
            "created_at",
        )
        read_only_fields = fields


class OrderListSerializer(serializers.ModelSerializer):
    asset_detail = AssetSummarySerializer(source="asset", read_only=True)
    assignee_name = serializers.SerializerMethodField()
    assignee_display = serializers.SerializerMethodField()
    assignee_active = serializers.SerializerMethodField()
    status_display = serializers.CharField(source="get_status_display", read_only=True)
    priority_display = serializers.CharField(source="get_priority_display", read_only=True)
    origin = serializers.SerializerMethodField()

    class Meta:
        model = MaintenanceOrder
        fields = (
            "id",
            "number",
            "asset",
            "asset_detail",
            "description",
            "priority",
            "priority_display",
            "due_date",
            "status",
            "status_display",
            "assignee",
            "assignee_name",
            "assignee_display",
            "assignee_active",
            "due_state",
            "opened_at",
            "started_at",
            "closed_at",
            "closed_late",
            "created_at",
            "origin",
        )
        read_only_fields = fields

    def get_assignee_active(self, obj: MaintenanceOrder) -> bool | None:
        if obj.assignee is None:
            return None
        return obj.assignee.is_active

    def get_assignee_name(self, obj: MaintenanceOrder) -> str | None:
        if not obj.assignee:
            return None
        return obj.assignee.display_name

    def get_assignee_display(self, obj: MaintenanceOrder) -> str:
        if not obj.assignee:
            return "Sem responsável"
        if not obj.assignee.is_active:
            return "Sem responsável ativo"
        return obj.assignee.display_name

    def get_origin(self, obj: MaintenanceOrder) -> str | None:
        if not self.context.get("origin"):
            return None
        return obj.asset.hierarchy_label


class OrderDetailSerializer(OrderListSerializer):
    events = OrderEventSerializer(many=True, read_only=True)
    created_by_name = serializers.CharField(
        source="created_by.display_name", read_only=True, default=""
    )

    class Meta(OrderListSerializer.Meta):
        fields = OrderListSerializer.Meta.fields + (
            "executed_service",
            "hours_worked",
            "materials",
            "cancel_reason",
            "created_by",
            "created_by_name",
            "events",
        )
        read_only_fields = fields


class OrderCreateSerializer(serializers.Serializer):
    asset = serializers.PrimaryKeyRelatedField(
        queryset=Asset.objects.all(),
        error_messages={
            "does_not_exist": "Ativo inexistente ou arquivado.",
            "incorrect_type": "Identificador de ativo inválido.",
            "required": "O ativo é obrigatório.",
            "null": "O ativo é obrigatório.",
        },
    )
    description = serializers.CharField(allow_blank=False)
    priority = serializers.ChoiceField(
        choices=MaintenanceOrder.Priority.choices,
        required=False,
        default=MaintenanceOrder.Priority.MEDIA,
    )
    due_date = serializers.DateField(required=False, allow_null=True)
    status = serializers.ChoiceField(
        choices=[MaintenanceOrder.Status.SOLICITADA, MaintenanceOrder.Status.ABERTA],
        required=False,
        default=MaintenanceOrder.Status.SOLICITADA,
    )

    def validate_asset(self, asset: Asset) -> Asset:
        if asset.is_archived:
            raise serializers.ValidationError("O ativo está arquivado.")
        return asset


class OrderUpdateSerializer(serializers.Serializer):
    due_date = serializers.DateField(required=False, allow_null=True)
    priority = serializers.ChoiceField(choices=MaintenanceOrder.Priority.choices, required=False)


class ApproveSerializer(serializers.Serializer):
    due_date = serializers.DateField(required=False, allow_null=True)
    priority = serializers.ChoiceField(choices=MaintenanceOrder.Priority.choices, required=False)


class StartSerializer(serializers.Serializer):
    note = serializers.CharField(required=False, allow_blank=True)


class CloseSerializer(serializers.Serializer):
    executed_service = serializers.CharField(allow_blank=False)
    hours_worked = serializers.DecimalField(
        max_digits=6, decimal_places=2, required=False, allow_null=True, min_value=0
    )
    materials = serializers.CharField(required=False, allow_blank=True, default="")
    note = serializers.CharField(required=False, allow_blank=True)


class CancelSerializer(serializers.Serializer):
    cancel_reason = serializers.CharField(allow_blank=False)


class ReopenSerializer(serializers.Serializer):
    due_date = serializers.DateField(required=True)
    note = serializers.CharField(required=False, allow_blank=True)


class AssignSerializer(serializers.Serializer):
    assignee = serializers.PrimaryKeyRelatedField(
        queryset=User.objects.filter(is_active=True),
        required=True,
        allow_null=True,
        error_messages={
            "does_not_exist": "Responsável inexistente ou inativo.",
            "required": "Informe o responsável.",
        },
    )
