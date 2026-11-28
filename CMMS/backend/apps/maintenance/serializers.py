"""Serializers das ordens de manutenção."""

from __future__ import annotations

from rest_framework import serializers

from apps.inventory.models import Asset
from apps.maintenance.models import MaintenanceOrder, OrderEvent, OrderPriority
from apps.maintenance.services import create_order, deadline_state_for


class OrderEventSerializer(serializers.ModelSerializer):
    actor_name = serializers.CharField(source="actor.full_name", read_only=True, default=None)

    class Meta:
        model = OrderEvent
        fields = (
            "id",
            "event_type",
            "from_status",
            "to_status",
            "actor",
            "actor_name",
            "message",
            "created_at",
        )


class OrderListSerializer(serializers.ModelSerializer):
    number = serializers.CharField(read_only=True)
    asset_name = serializers.CharField(source="asset.name", read_only=True)
    asset_code = serializers.CharField(source="asset.code", read_only=True)
    plant_unit = serializers.UUIDField(
        source="asset.line.department.plant_unit_id", read_only=True
    )
    plant_unit_name = serializers.CharField(
        source="asset.line.department.plant_unit.name", read_only=True
    )
    department_name = serializers.CharField(source="asset.line.department.name", read_only=True)
    line_name = serializers.CharField(source="asset.line.name", read_only=True)
    status_display = serializers.CharField(source="get_status_display", read_only=True)
    priority_display = serializers.CharField(source="get_priority_display", read_only=True)
    assignee_name = serializers.CharField(source="assignee.full_name", read_only=True, default=None)
    deadline_state = serializers.SerializerMethodField()

    class Meta:
        model = MaintenanceOrder
        fields = (
            "id",
            "number",
            "title",
            "asset",
            "asset_name",
            "asset_code",
            "plant_unit",
            "plant_unit_name",
            "department_name",
            "line_name",
            "status",
            "status_display",
            "priority",
            "priority_display",
            "assignee",
            "assignee_name",
            "due_date",
            "deadline_state",
            "opened_at",
            "closed_at",
        )
        read_only_fields = fields

    def get_deadline_state(self, obj) -> str:
        annotated = getattr(obj, "deadline_status", None)
        return annotated or deadline_state_for(obj)


class OrderDetailSerializer(OrderListSerializer):
    requested_by_name = serializers.CharField(
        source="requested_by.full_name", read_only=True, default=None
    )
    events = OrderEventSerializer(many=True, read_only=True)

    class Meta(OrderListSerializer.Meta):
        fields = (*OrderListSerializer.Meta.fields, "description", "requested_by_name",
                  "started_at", "executed_service", "hours_worked", "materials",
                  "cancellation_reason", "closed_late", "created_at", "updated_at", "events")
        read_only_fields = fields


class OrderCreateSerializer(serializers.Serializer):
    asset = serializers.PrimaryKeyRelatedField(
        queryset=Asset.objects.filter(is_archived=False)
    )
    title = serializers.CharField(max_length=160)
    description = serializers.CharField()
    priority = serializers.ChoiceField(
        choices=OrderPriority.choices, default=OrderPriority.MEDIA
    )
    due_date = serializers.DateField(required=False, allow_null=True)

    def create(self, validated_data):
        return create_order(actor=self.context["request"].user, **validated_data)


class OrderApproveSerializer(serializers.Serializer):
    due_date = serializers.DateField(required=False, allow_null=True)
    priority = serializers.ChoiceField(choices=OrderPriority.choices, required=False)


class OrderAssignSerializer(serializers.Serializer):
    assignee = serializers.IntegerField(required=False, allow_null=True)


class OrderCloseSerializer(serializers.Serializer):
    executed_service = serializers.CharField()
    hours_worked = serializers.DecimalField(
        max_digits=7, decimal_places=2, required=False, allow_null=True, min_value=0
    )
    materials = serializers.CharField(required=False, allow_blank=True)


class OrderCancelSerializer(serializers.Serializer):
    reason = serializers.CharField()


class OrderReopenSerializer(serializers.Serializer):
    due_date = serializers.DateField(required=False, allow_null=True)
