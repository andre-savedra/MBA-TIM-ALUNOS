from __future__ import annotations

from rest_framework import serializers

from apps.ml.models import AnomalyEvent, AnomalyModel


class AnomalyEventSerializer(serializers.ModelSerializer):
    order_number = serializers.IntegerField(source="order.number", read_only=True, default=None)
    order_status = serializers.CharField(source="order.status", read_only=True, default=None)
    order_id = serializers.UUIDField(source="order.id", read_only=True, default=None)

    class Meta:
        model = AnomalyEvent
        fields = [
            "id",
            "reading_at",
            "score",
            "threshold",
            "contributions",
            "origin",
            "order_id",
            "order_number",
            "order_status",
            "order_created",
            "created_at",
        ]


class AnomalyModelSerializer(serializers.ModelSerializer):
    asset_name = serializers.CharField(source="asset.name", read_only=True)
    source_topic = serializers.CharField(source="source.topic", read_only=True, default=None)
    deployment_display = serializers.CharField(source="get_deployment_display", read_only=True)
    edge_online = serializers.SerializerMethodField()
    orders_opened = serializers.SerializerMethodField()

    class Meta:
        model = AnomalyModel
        fields = [
            "id",
            "name",
            "asset",
            "asset_name",
            "source",
            "source_topic",
            "data_origin",
            "variables",
            "params",
            "metrics",
            "failure_marks",
            "persistence",
            "max_gap_minutes",
            "deployment",
            "deployment_display",
            "edge_broker_url",
            "edge_topic",
            "edge_last_seen_at",
            "edge_status",
            "edge_online",
            "last_score",
            "last_status",
            "last_reading_at",
            "consecutive",
            "readings_evaluated",
            "orders_opened",
            "created_at",
        ]
        read_only_fields = fields

    def get_edge_online(self, obj) -> bool:  # noqa: ANN001
        from datetime import timedelta

        from django.utils import timezone

        return bool(
            obj.edge_last_seen_at and timezone.now() - obj.edge_last_seen_at < timedelta(seconds=45)
        )

    def get_orders_opened(self, obj) -> int:  # noqa: ANN001
        return obj.events.filter(order_created=True).count()


class TrainSerializer(serializers.Serializer):
    name = serializers.CharField(max_length=120)
    asset = serializers.UUIDField()
    source = serializers.UUIDField(required=False, allow_null=True)
    data_origin = serializers.ChoiceField(choices=AnomalyModel.Origin.choices)
    variables = serializers.ListField(child=serializers.CharField(), min_length=1, max_length=40)
    failures = serializers.ListField(child=serializers.CharField(), required=False, default=list)
    persistence = serializers.IntegerField(min_value=1, max_value=20, default=3)
    readings = serializers.ListField(child=serializers.DictField(), min_length=20, max_length=20000)


class DeploySerializer(serializers.Serializer):
    deployment = serializers.ChoiceField(choices=AnomalyModel.Deployment.choices)
    persistence = serializers.IntegerField(min_value=1, max_value=20, required=False)
    edge_broker_url = serializers.CharField(max_length=255, required=False, allow_blank=True)
    edge_topic = serializers.CharField(max_length=255, required=False, allow_blank=True)


class EdgePackageSerializer(serializers.Serializer):
    system = serializers.ChoiceField(choices=["windows", "mac", "linux"])
    cmms_url = serializers.URLField(required=False, allow_blank=True)


class EdgeHeartbeatSerializer(serializers.Serializer):
    model_id = serializers.UUIDField()
    broker_connected = serializers.BooleanField()
    broker_url = serializers.CharField(required=False, allow_blank=True)
    topic = serializers.CharField(required=False, allow_blank=True)
    messages_received = serializers.IntegerField(min_value=0, required=False, default=0)
    readings_evaluated = serializers.IntegerField(min_value=0, required=False, default=0)
    last_score = serializers.FloatField(required=False, allow_null=True)
    last_status = serializers.CharField(required=False, allow_blank=True)
    last_reading_at = serializers.DateTimeField(required=False, allow_null=True)
    consecutive = serializers.IntegerField(min_value=0, required=False, default=0)
    host = serializers.CharField(required=False, allow_blank=True, max_length=120)


class EdgeAnomalySerializer(serializers.Serializer):
    model_id = serializers.UUIDField()
    reading_at = serializers.DateTimeField()
    score = serializers.FloatField()
    contributions = serializers.ListField(
        child=serializers.DictField(), required=False, default=list
    )
    host = serializers.CharField(required=False, allow_blank=True, max_length=120)
