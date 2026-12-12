from __future__ import annotations

import logging

from django.utils import timezone
from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response

from apps.accounts.permissions import IsAdmin
from apps.api_keys.models import VALID_SCOPES, ApiKey, ApiKeyAuditLog
from apps.api_keys.serializers import (
    ApiKeyAuditLogSerializer,
    ApiKeyCreateSerializer,
    ApiKeyScopeUpdateSerializer,
    ApiKeySerializer,
)

logger = logging.getLogger(__name__)


class ApiKeyViewSet(viewsets.ModelViewSet):
    """Gestão de chaves de API exclusiva do ADMIN.

    O valor em claro só aparece na resposta da criação.
    """

    queryset = ApiKey.objects.select_related("service_user").all()
    serializer_class = ApiKeySerializer
    permission_classes = [IsAdmin]
    http_method_names = ["get", "post", "patch", "delete", "head", "options"]

    def create(self, request, *args, **kwargs):  # noqa: ANN002, ANN003
        serializer = ApiKeyCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        key, raw = ApiKey.generate(
            name=data["name"],
            service_user=data["service_user"],
            scopes=data["scopes"],
            expires_at=data.get("expires_at"),
            created_by=request.user,
        )
        ApiKeyAuditLog.objects.create(
            api_key=key,
            action=ApiKeyAuditLog.Action.CREATED,
            actor=request.user,
            detail={"scopes": key.scopes, "expires_at": str(key.expires_at or "")},
        )
        # O valor em claro só existe nesta resposta; nunca é logado.
        payload = ApiKeySerializer(key).data
        payload["key"] = raw
        return Response(payload, status=status.HTTP_201_CREATED)

    def partial_update(self, request, *args, **kwargs):  # noqa: ANN002, ANN003
        key = self.get_object()
        if key.is_revoked:
            return Response(
                {"detail": "Chave revogada não pode ser alterada. Crie uma nova chave."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        serializer = ApiKeyScopeUpdateSerializer(data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        if "scopes" in data:
            key.scopes = data["scopes"]
        if "expires_at" in data:
            key.expires_at = data["expires_at"]
        key.save(update_fields=["scopes", "expires_at"])
        ApiKeyAuditLog.objects.create(
            api_key=key,
            action=ApiKeyAuditLog.Action.SCOPE_CHANGED,
            actor=request.user,
            detail={"scopes": key.scopes},
        )
        return Response(ApiKeySerializer(key).data)

    @action(detail=True, methods=["post"])
    def revoke(self, request, pk=None):  # noqa: ANN001
        key = self.get_object()
        if key.is_revoked:
            return Response(
                {"detail": "Chave já revogada. Crie uma nova chave."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        key.revoked_at = timezone.now()
        key.revoked_by = request.user
        key.save(update_fields=["revoked_at", "revoked_by"])
        ApiKeyAuditLog.objects.create(
            api_key=key,
            action=ApiKeyAuditLog.Action.REVOKED,
            actor=request.user,
            detail={"revoked_at": key.revoked_at.isoformat()},
        )
        logger.info("API key revogada id=%s por user=%s", key.pk, request.user.pk)
        return Response(ApiKeySerializer(key).data)

    @action(detail=False, methods=["get"], url_path="scopes")
    def scopes(self, request):  # noqa: ANN001, ARG002
        return Response([{"value": scope, "label": label} for scope, label in VALID_SCOPES.items()])

    @action(detail=False, methods=["get"], url_path="audit")
    def audit(self, request):  # noqa: ANN001
        qs = ApiKeyAuditLog.objects.select_related("actor", "api_key").all()
        return Response(ApiKeyAuditLogSerializer(qs[:200], many=True).data)
