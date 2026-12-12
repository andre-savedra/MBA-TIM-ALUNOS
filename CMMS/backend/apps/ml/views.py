from __future__ import annotations

from django.http import HttpResponse
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.parsers import FormParser, JSONParser, MultiPartParser
from rest_framework.permissions import BasePermission
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.permissions import HasCapability
from apps.api_keys.models import ApiKey
from apps.api_keys.permissions import HasApiScope
from apps.ml import services
from apps.ml.models import AnomalyDetector
from apps.ml.serializers import (
    AnomalyDetectorCreateSerializer,
    AnomalyDetectorSerializer,
    AnomalyEventSerializer,
    DeploySerializer,
    EdgeAnomalySerializer,
    EdgeHeartbeatSerializer,
    EdgePackageSerializer,
)
from apps.telemetry.models import TelemetrySource
from apps.telemetry.services import parse_since

WRITE_ACTIONS = {"create", "destroy", "update", "partial_update", "deploy", "edge_package"}


class MlPermissionMixin:
    def get_permissions(self):
        write = getattr(self, "action", None) in WRITE_ACTIONS
        self.required_capability = "telemetry.manage" if write else "telemetry.view"
        self.required_api_scope = "telemetry:write" if write else "telemetry:read"
        return [HasCapability(), HasApiScope()]


class DatasetFromSourceView(APIView):
    """Histórico do ativo convertido em leituras numéricas."""

    required_capability = "telemetry.view"
    required_api_scope = "telemetry:read"
    permission_classes = [HasCapability, HasApiScope]

    def get(self, request, source_id):  # noqa: ANN001
        source = get_object_or_404(TelemetrySource.objects.select_related("asset"), pk=source_id)
        try:
            start = parse_since(request.query_params.get("start"))
            end = parse_since(request.query_params.get("end"), end_of_day=True)
        except ValueError as exc:
            raise ValidationError({"detail": str(exc)}) from exc
        if start and end and start > end:
            raise ValidationError({"detail": "A data inicial não pode ser posterior à final."})
        return Response(services.dataset_from_source(source, start, end))


class ImportDatasetView(APIView):
    """Importa um JSON de telemetria sem gravar no banco."""

    parser_classes = [MultiPartParser, FormParser, JSONParser]
    required_capability = "telemetry.view"
    required_api_scope = "telemetry:read"
    permission_classes = [HasCapability, HasApiScope]

    def post(self, request):  # noqa: ANN001
        file = request.FILES.get("file")
        if file is not None:
            data = services.import_dataset(file)
        elif request.data:
            data = services.import_document(request.data)
        else:
            raise ValidationError({"file": "Envie um arquivo JSON ou o conteúdo no corpo."})
        return Response(
            {
                **data,
                "source": None,
                "asset": None,
            }
        )


class AnomalyDetectorViewSet(MlPermissionMixin, viewsets.ModelViewSet):
    http_method_names = ["get", "post", "delete", "head", "options"]

    def get_queryset(self):  # noqa: ANN201
        queryset = AnomalyDetector.objects.select_related("asset", "source", "edge_api_key").all()
        asset = self.request.query_params.get("asset")
        if asset:
            queryset = queryset.filter(asset_id=asset)
        return queryset

    def get_serializer_class(self):
        if self.action == "create":
            return AnomalyDetectorCreateSerializer
        return AnomalyDetectorSerializer

    def create(self, request, *args, **kwargs):  # noqa: ANN002, ANN003
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        detector = services.train_detector(
            user=request.user,
            name=data["name"],
            asset=data["asset"],
            source=data.get("source"),
            origin=data.get("origin", "history"),
            variables=data["variables"],
            failures_marked=data.get("failures_marked") or [],
            persistence=data.get("persistence", 3),
            max_gap_minutes=data.get("max_gap_minutes", 30),
            readings=data.get("readings"),
            start=data.get("start"),
            end=data.get("end"),
        )
        return Response(AnomalyDetectorSerializer(detector).data, status=status.HTTP_201_CREATED)

    @action(detail=True, methods=["post"])
    def deploy(self, request, pk=None):  # noqa: ANN001
        detector = self.get_object()
        serializer = DeploySerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        services.deploy_detector(
            detector,
            deployment=data["deployment"],
            persistence=data.get("persistence"),
            max_gap_minutes=data.get("max_gap_minutes"),
            edge=data.get("edge"),
        )
        return Response(AnomalyDetectorSerializer(detector).data)

    @action(detail=True, methods=["get"])
    def events(self, request, pk=None):  # noqa: ANN001, ARG002
        detector = self.get_object()
        queryset = detector.events.select_related("order").all()[:200]
        return Response(
            {
                "count": detector.events.count(),
                "results": AnomalyEventSerializer(queryset, many=True).data,
            }
        )

    @action(detail=True, methods=["post"], url_path="edge-package")
    def edge_package(self, request, pk=None):  # noqa: ANN001
        detector = self.get_object()
        serializer = EdgePackageSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        system = serializer.validated_data["system"]

        if detector.deployment != AnomalyDetector.Deployment.EDGE:
            raise ValidationError({"detail": "Ative o modo edge antes de baixar o pacote."})
        if not detector.edge_broker_url or not detector.edge_topic:
            raise ValidationError(
                {"detail": "Informe o broker local e o tópico antes de baixar o pacote."}
            )

        _, raw_key = services.rotate_edge_key(detector, request.user)
        content = services.build_edge_package(
            detector,
            system=system,
            base_url=services.public_base_url(request),
            raw_key=raw_key,
        )
        response = HttpResponse(content, content_type="application/zip")
        response["Content-Disposition"] = f'attachment; filename="cmms-edge-{system}.zip"'
        response["X-Edge-Key-Prefix"] = detector.edge_api_key.prefix
        return response


class IsEdgeApiKey(BasePermission):
    message = "Credencial de edge inválida ou sem o escopo ml:edge."

    def has_permission(self, request, view) -> bool:  # noqa: ANN001, ARG002
        key = request.auth
        return isinstance(key, ApiKey) and key.has_scope("ml:edge") and key.is_valid


def _edge_detector(request) -> AnomalyDetector:  # noqa: ANN001
    detector = (
        AnomalyDetector.objects.filter(edge_api_key=request.auth).select_related("asset").first()
    )
    if detector is None:
        raise PermissionDenied("A chave não está vinculada a um modelo de anomalia.")
    return detector


class EdgeHeartbeatView(APIView):
    permission_classes = [IsEdgeApiKey]

    def post(self, request):  # noqa: ANN001
        detector = _edge_detector(request)
        serializer = EdgeHeartbeatSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data

        detector.edge_last_contact_at = timezone.now()
        detector.edge_status = {
            "connected": bool(data["connected"]),
            "broker_url": data["broker_url"],
            "topic": data["topic"],
            "messages": data["messages"],
            "hostname": data["hostname"],
            "status": data["status"],
            "received_at": detector.edge_last_contact_at.isoformat(),
        }
        if data.get("last_score") is not None:
            detector.last_score = data["last_score"]
        detector.save(
            update_fields=["edge_last_contact_at", "edge_status", "last_score", "updated_at"]
        )
        return Response({"ok": True, "model": str(detector.id)})


class EdgeAnomalyView(APIView):
    permission_classes = [IsEdgeApiKey]

    def post(self, request):  # noqa: ANN001
        detector = _edge_detector(request)
        if detector.deployment != AnomalyDetector.Deployment.EDGE:
            return Response(
                {"detail": "O modelo não está em modo edge."},
                status=status.HTTP_409_CONFLICT,
            )
        serializer = EdgeAnomalySerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        threshold = data.get("threshold") or detector.threshold

        detector.last_score = data["score"]
        detector.last_status = AnomalyDetector.RuntimeStatus.ANOMALY
        detector.last_reading_at = data["reading_at"]
        detector.consecutive = data.get("consecutive") or detector.persistence
        detector.evaluated += 1
        detector.save(
            update_fields=[
                "last_score",
                "last_status",
                "last_reading_at",
                "consecutive",
                "evaluated",
                "updated_at",
            ]
        )

        result = services.record_anomaly(
            detector,
            reading_at=data["reading_at"],
            score=data["score"],
            threshold=threshold,
            contributions=data.get("contributions") or [],
            origin="edge",
            hostname=data.get("hostname") or "",
        )
        payload = {
            "ok": True,
            "event": AnomalyEventSerializer(result["event"]).data,
            "order": AnomalyEventSerializer(result["event"]).data["order"],
            "order_created": result["order_created"],
            "duplicate": result["duplicate"],
        }
        return Response(
            payload,
            status=status.HTTP_200_OK if result["duplicate"] else status.HTTP_201_CREATED,
        )
