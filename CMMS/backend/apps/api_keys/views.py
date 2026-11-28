"""API administrativa de chaves de API."""

from __future__ import annotations

from django.utils import timezone
from rest_framework import mixins, status, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response

from apps.accounts.permissions import IsAdminRole
from apps.api_keys.models import SCOPES, ApiKey, ApiKeyEvent
from apps.api_keys.permissions import HasApiScope  # noqa: F401  (reexport para views de integração)
from apps.api_keys.serializers import (
    ApiKeyCreateSerializer,
    ApiKeyEventSerializer,
    ApiKeySerializer,
)


class ApiKeyViewSet(
    mixins.ListModelMixin,
    mixins.RetrieveModelMixin,
    mixins.CreateModelMixin,
    viewsets.GenericViewSet,
):
    """Somente administradores emitem, listam ou revogam chaves."""

    permission_classes = [IsAdminRole]
    queryset = ApiKey.objects.select_related("service_user", "created_by").all()

    def get_serializer_class(self):
        return ApiKeyCreateSerializer if self.action == "create" else ApiKeySerializer

    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        api_key = serializer.save()
        data = ApiKeySerializer(api_key).data
        data["key"] = api_key.plain_key
        data["warning"] = "Guarde este valor agora. Ele não será exibido novamente."
        return Response(data, status=status.HTTP_201_CREATED)

    @action(detail=True, methods=["post"])
    def revoke(self, request, pk=None):
        api_key = self.get_object()
        if api_key.is_revoked:
            return Response(
                {"detail": "Chave já revogada. Crie uma nova chave."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        api_key.revoked_at = timezone.now()
        api_key.save(update_fields=["revoked_at"])
        ApiKeyEvent.objects.create(
            api_key=api_key, action="revoked", actor=request.user, detail={}
        )
        return Response(ApiKeySerializer(api_key).data)

    @action(detail=True, methods=["get"])
    def events(self, request, pk=None):
        api_key = self.get_object()
        return Response(ApiKeyEventSerializer(api_key.events.all(), many=True).data)

    @action(detail=False, methods=["get"])
    def scopes(self, request):
        return Response([{"value": key, "label": label} for key, label in SCOPES.items()])
