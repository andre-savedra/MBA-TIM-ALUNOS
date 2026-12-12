from __future__ import annotations

import json

from django.http import HttpResponse
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import mixins, status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import ValidationError
from rest_framework.parsers import MultiPartParser
from rest_framework.permissions import BasePermission
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.permissions import HasCapability
from apps.api_keys.authentication import ApiKeyAuthentication
from apps.api_keys.models import ApiKey
from apps.api_keys.permissions import HasApiScope
from apps.inventory.models import Asset
from apps.ml import engine
from apps.ml.models import AnomalyModel
from apps.ml.serializers import (
    AnomalyEventSerializer,
    AnomalyModelSerializer,
    DeploySerializer,
    EdgeAnomalySerializer,
    EdgeHeartbeatSerializer,
    EdgePackageSerializer,
    TrainSerializer,
)
from apps.ml.services import (
    EDGE_SCOPE,
    build_edge_package,
    dataset_from_import,
    dataset_from_messages,
    issue_edge_key,
    register_episode,
)
from apps.telemetry.models import TelemetrySource
from apps.telemetry.services import parse_since, query_messages

MAX_IMPORT_BYTES = 25 * 1024 * 1024


class MlPermissionMixin:
    write_actions = {"create", "destroy", "deploy", "edge_package"}

    def get_permissions(self):
        write = getattr(self, "action", None) in self.write_actions or self.request.method == "POST"
        self.required_capability = "telemetry.manage" if write else "telemetry.view"
        self.required_api_scope = "telemetry:write" if write else "telemetry:read"
        return [HasCapability(), HasApiScope()]


class SourceDatasetView(MlPermissionMixin, APIView):
    """Histórico do ativo convertido em leituras numéricas para o treino."""

    def get(self, request, pk):  # noqa: ANN001
        source = get_object_or_404(TelemetrySource, pk=pk)
        try:
            start = parse_since(request.query_params.get("start"))
            end = parse_since(request.query_params.get("end"), end_of_day=True)
        except ValueError as exc:
            raise ValidationError({"detail": str(exc)}) from exc
        messages = query_messages(source, start, end).values_list("received_at", "payload")[:5000]
        return Response(dataset_from_messages(list(messages)))


class ImportDatasetView(MlPermissionMixin, APIView):
    """JSON enviado pelo usuário (ex.: exportação do MFM), sem gravar no banco."""

    parser_classes = [MultiPartParser]

    def get_permissions(self):
        self.required_capability = "telemetry.view"
        self.required_api_scope = "telemetry:read"
        return [HasCapability(), HasApiScope()]

    def post(self, request):  # noqa: ANN001
        upload = request.FILES.get("file")
        if upload is None:
            raise ValidationError({"file": "Envie um arquivo JSON."})
        if upload.size > MAX_IMPORT_BYTES:
            raise ValidationError({"file": "Arquivo maior que 25 MB."})
        try:
            document = json.loads(upload.read().decode("utf-8-sig"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise ValidationError({"file": f"JSON inválido: {exc}"}) from exc
        try:
            return Response(dataset_from_import(document))
        except ValueError as exc:
            raise ValidationError({"file": str(exc)}) from exc


class AnomalyModelViewSet(
    MlPermissionMixin,
    mixins.ListModelMixin,
    mixins.RetrieveModelMixin,
    mixins.DestroyModelMixin,
    viewsets.GenericViewSet,
):
    serializer_class = AnomalyModelSerializer

    def get_queryset(self):
        qs = AnomalyModel.objects.select_related("asset", "source")
        for param in ("asset", "source"):
            value = self.request.query_params.get(param)
            if value:
                qs = qs.filter(**{f"{param}_id": value})
        return qs

    def create(self, request):  # noqa: ANN001
        """Treina e salva o modelo. Devolve métricas e os scores do período."""

        data = TrainSerializer(data=request.data)
        data.is_valid(raise_exception=True)
        body = data.validated_data
        asset = get_object_or_404(Asset, pk=body["asset"])
        source = None
        if body.get("source"):
            source = get_object_or_404(TelemetrySource, pk=body["source"])
        try:
            trained = engine.fit(
                body["readings"], body["variables"], body["failures"], body["persistence"]
            )
        except (ValueError, KeyError, TypeError) as exc:
            raise ValidationError({"detail": str(exc)}) from exc
        model = AnomalyModel.objects.create(
            name=body["name"],
            asset=asset,
            source=source,
            data_origin=body["data_origin"],
            variables=[item["name"] for item in trained["params"]["variables"]],
            params=trained["params"],
            metrics=trained["metrics"],
            failure_marks=body["failures"],
            persistence=body["persistence"],
            edge_topic=source.topic if source else "",
            created_by=request.user,
        )
        payload = AnomalyModelSerializer(model).data
        payload["scores"] = trained["scores"]
        return Response(payload, status=status.HTTP_201_CREATED)

    @action(detail=True, methods=["post"])
    def deploy(self, request, pk=None):  # noqa: ANN001
        model = self.get_object()
        data = DeploySerializer(data=request.data)
        data.is_valid(raise_exception=True)
        body = data.validated_data
        if body["deployment"] == AnomalyModel.Deployment.BACKGROUND and not model.source_id:
            raise ValidationError(
                {"deployment": "Para rodar no CMMS, o modelo precisa de um ativo com fonte MQTT."}
            )
        for field in ("persistence", "edge_broker_url", "edge_topic"):
            if field in body:
                setattr(model, field, body[field])
        model.deployment = body["deployment"]
        # Recomeça a contagem: a sequência anterior não vale para o novo modo.
        model.consecutive = 0
        model.last_reading_at = None
        model.save()
        return Response(AnomalyModelSerializer(model).data)

    @action(detail=True, methods=["post"], url_path="edge-package")
    def edge_package(self, request, pk=None):  # noqa: ANN001
        model = self.get_object()
        data = EdgePackageSerializer(data=request.data)
        data.is_valid(raise_exception=True)
        body = data.validated_data
        cmms_url = body.get("cmms_url") or request.build_absolute_uri("/").rstrip("/")
        if model.deployment != AnomalyModel.Deployment.EDGE:
            model.deployment = AnomalyModel.Deployment.EDGE
            model.consecutive = 0
            model.save(update_fields=["deployment", "consecutive", "updated_at"])
        raw = issue_edge_key(model, request.user)
        try:
            content = build_edge_package(model, body["system"], cmms_url, raw)
        except FileNotFoundError as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_503_SERVICE_UNAVAILABLE)
        name = f"cmms-edge-{body['system']}.zip"
        response = HttpResponse(content, content_type="application/zip")
        response["Content-Disposition"] = f'attachment; filename="{name}"'
        return response

    @action(detail=True, methods=["get"])
    def events(self, request, pk=None):  # noqa: ANN001
        model = self.get_object()
        events = model.events.select_related("order")[:50]
        return Response(AnomalyEventSerializer(events, many=True).data)


# ---------------------------------------------------------------- edge
class IsEdgeKeyForModel(BasePermission):
    """Somente a chave gerada para aquele modelo, com escopo ml:edge."""

    message = "Chave de edge inválida para este modelo."

    def has_permission(self, request, view) -> bool:  # noqa: ANN001, ARG002
        auth = getattr(request, "auth", None)
        return isinstance(auth, ApiKey) and auth.has_scope(EDGE_SCOPE)


def _edge_model(request, model_id) -> AnomalyModel:  # noqa: ANN001
    model = get_object_or_404(AnomalyModel.objects.select_related("asset"), pk=model_id)
    if model.edge_api_key_id != request.auth.pk:
        from rest_framework.exceptions import PermissionDenied

        raise PermissionDenied("Esta chave não pertence a este modelo. Baixe o pacote novamente.")
    return model


class EdgeHeartbeatView(APIView):
    authentication_classes = [ApiKeyAuthentication]
    permission_classes = [IsEdgeKeyForModel]

    def post(self, request):  # noqa: ANN001
        data = EdgeHeartbeatSerializer(data=request.data)
        data.is_valid(raise_exception=True)
        body = data.validated_data
        model = _edge_model(request, body["model_id"])
        model.edge_last_seen_at = timezone.now()
        model.edge_status = {
            "broker_connected": body["broker_connected"],
            "broker_url": body.get("broker_url", ""),
            "topic": body.get("topic", ""),
            "messages_received": body.get("messages_received", 0),
            "host": body.get("host", ""),
        }
        fields = ["edge_last_seen_at", "edge_status", "updated_at"]
        if model.deployment == AnomalyModel.Deployment.EDGE:
            model.readings_evaluated = body.get("readings_evaluated", 0)
            model.consecutive = body.get("consecutive", 0)
            model.last_score = body.get("last_score")
            model.last_status = body.get("last_status", "")
            model.last_reading_at = body.get("last_reading_at")
            fields += [
                "readings_evaluated",
                "consecutive",
                "last_score",
                "last_status",
                "last_reading_at",
            ]
        model.save(update_fields=fields)
        return Response(
            {
                "ok": True,
                "model_name": model.name,
                "asset_name": model.asset.name,
                "active": model.deployment == AnomalyModel.Deployment.EDGE,
                "server_time": timezone.now().isoformat(),
            }
        )


class EdgeAnomalyView(APIView):
    authentication_classes = [ApiKeyAuthentication]
    permission_classes = [IsEdgeKeyForModel]

    def post(self, request):  # noqa: ANN001
        data = EdgeAnomalySerializer(data=request.data)
        data.is_valid(raise_exception=True)
        body = data.validated_data
        model = _edge_model(request, body["model_id"])
        if model.deployment != AnomalyModel.Deployment.EDGE:
            return Response(
                {"detail": "O modelo não está em modo edge no CMMS. Nenhuma ordem aberta."},
                status=status.HTTP_409_CONFLICT,
            )
        result = {"score": body["score"], "contributions": body.get("contributions", [])}
        event, order, created = register_episode(
            model, body["reading_at"], result, "edge", host=body.get("host", "")
        )
        return Response(
            {
                "event_id": str(event.id),
                "order_number": order.number if order else None,
                "order_created": created,
            },
            status=status.HTTP_201_CREATED if created else status.HTTP_200_OK,
        )
