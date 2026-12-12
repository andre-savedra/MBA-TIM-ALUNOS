from __future__ import annotations

from rest_framework import serializers

from apps.inventory.models import Asset
from apps.ml.models import AnomalyDetector, AnomalyEvent
from apps.telemetry.models import TelemetrySource
from apps.telemetry.services import parse_since


class AnomalyEventSerializer(serializers.ModelSerializer):
    order = serializers.SerializerMethodField()
    origin_display = serializers.CharField(source="get_origin_display", read_only=True)

    class Meta:
        model = AnomalyEvent
        fields = (
            "id",
            "reading_at",
            "score",
            "threshold",
            "contributions",
            "origin",
            "origin_display",
            "hostname",
            "order",
            "order_created",
            "created_at",
        )
        read_only_fields = fields

    def get_order(self, obj: AnomalyEvent) -> dict | None:
        order = obj.order
        if order is None:
            return None
        return {
            "id": str(order.id),
            "number": order.number,
            "status": order.status,
            "status_display": order.get_status_display(),
        }


class AnomalyDetectorSerializer(serializers.ModelSerializer):
    asset_name = serializers.CharField(source="asset.name", read_only=True)
    asset_code = serializers.CharField(source="asset.code", read_only=True)
    source_topic = serializers.CharField(source="source.topic", read_only=True, default=None)
    edge = serializers.SerializerMethodField()
    runtime = serializers.SerializerMethodField()

    class Meta:
        model = AnomalyDetector
        fields = (
            "id",
            "name",
            "asset",
            "asset_name",
            "asset_code",
            "source",
            "source_topic",
            "origin",
            "variables",
            "metrics",
            "failures_marked",
            "persistence",
            "max_gap_minutes",
            "deployment",
            "edge",
            "runtime",
            "created_at",
            "updated_at",
        )
        read_only_fields = fields

    def get_edge(self, obj: AnomalyDetector) -> dict:
        return {
            "broker_url": obj.edge_broker_url,
            "topic": obj.edge_topic,
            "api_key_prefix": obj.edge_api_key.prefix if obj.edge_api_key else None,
            "last_contact_at": obj.edge_last_contact_at.isoformat()
            if obj.edge_last_contact_at
            else None,
            "status": obj.edge_status or {},
        }

    def get_runtime(self, obj: AnomalyDetector) -> dict:
        return obj.runtime_state()


class AnomalyDetectorCreateSerializer(serializers.Serializer):
    name = serializers.CharField(max_length=120)
    asset = serializers.PrimaryKeyRelatedField(queryset=Asset.objects.all())
    source = serializers.PrimaryKeyRelatedField(
        queryset=TelemetrySource.objects.all(), required=False, allow_null=True
    )
    origin = serializers.ChoiceField(choices=AnomalyDetector.Origin.choices, default="history")
    variables = serializers.ListField(child=serializers.CharField(), allow_empty=False)
    failures_marked = serializers.ListField(
        child=serializers.CharField(), required=False, default=list
    )
    persistence = serializers.IntegerField(min_value=1, max_value=99, default=3)
    max_gap_minutes = serializers.IntegerField(min_value=1, max_value=10080, default=30)
    readings = serializers.ListField(child=serializers.DictField(), required=False, allow_null=True)
    start = serializers.CharField(required=False, allow_blank=True)
    end = serializers.CharField(required=False, allow_blank=True)

    def validate_asset(self, asset: Asset) -> Asset:
        if asset.is_archived:
            raise serializers.ValidationError("O ativo está arquivado.")
        return asset

    def validate(self, attrs):
        source = attrs.get("source")
        if source is not None and source.asset_id != attrs["asset"].id:
            raise serializers.ValidationError(
                {"source": "A fonte de telemetria pertence a outro ativo."}
            )
        for field in ("start", "end"):
            if attrs.get(field):
                try:
                    attrs[field] = parse_since(attrs[field])
                except ValueError as exc:
                    raise serializers.ValidationError({field: str(exc)}) from exc
        return attrs


class DeploySerializer(serializers.Serializer):
    deployment = serializers.ChoiceField(choices=AnomalyDetector.Deployment.choices)
    persistence = serializers.IntegerField(min_value=1, max_value=99, required=False)
    max_gap_minutes = serializers.IntegerField(min_value=1, max_value=10080, required=False)
    edge = serializers.DictField(required=False)


class EdgePackageSerializer(serializers.Serializer):
    system = serializers.ChoiceField(choices=[("windows", "Windows"), ("mac", "macOS")])


class EdgeHeartbeatSerializer(serializers.Serializer):
    connected = serializers.BooleanField(required=False, default=False)
    broker_url = serializers.CharField(required=False, allow_blank=True, default="")
    topic = serializers.CharField(required=False, allow_blank=True, default="")
    messages = serializers.IntegerField(required=False, min_value=0, default=0)
    last_score = serializers.FloatField(required=False, allow_null=True, default=None)
    hostname = serializers.CharField(required=False, allow_blank=True, default="")
    status = serializers.CharField(required=False, allow_blank=True, default="")


class EdgeAnomalySerializer(serializers.Serializer):
    reading_at = serializers.DateTimeField()
    score = serializers.FloatField()
    threshold = serializers.FloatField(required=False, allow_null=True)
    contributions = serializers.ListField(
        child=serializers.DictField(), required=False, default=list
    )
    hostname = serializers.CharField(required=False, allow_blank=True, default="")
    consecutive = serializers.IntegerField(required=False, min_value=1, default=3)
