from __future__ import annotations

from django.contrib.auth import get_user_model
from django.utils import timezone
from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.jwt import (  # noqa: F401 (reexportado para config.urls)
    CookieTokenObtainPairView,
    CookieTokenRefreshView,
    LogoutView,
)
from apps.accounts.permissions import (
    ROLE_PERMISSIONS,
    HasCapability,
    IsAdmin,
    capabilities_for,
)
from apps.accounts.serializers import (
    ChangePasswordSerializer,
    ResetPasswordSerializer,
    UserAdminWriteSerializer,
    UserSerializer,
)

User = get_user_model()


class MeView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):  # noqa: ANN001
        data = UserSerializer(request.user).data
        data["permissions"] = sorted(capabilities_for(request.user))
        return Response(data)


class UserDirectoryView(APIView):
    """Lista enxuta de usuários elegíveis para atribuição de ordens."""

    permission_classes = [IsAuthenticated, HasCapability]
    required_capability = "orders.assign"

    def get(self, request):  # noqa: ANN001
        users = User.objects.filter(
            is_active=True,
            role__in=["manutencao", "analista_manutencao", "admin"],
        ).order_by("first_name", "email")
        return Response(
            [
                {
                    "id": str(user.pk),
                    "email": user.email,
                    "display_name": user.display_name,
                    "role": user.role,
                }
                for user in users
            ]
        )


class PermissionsMatrixView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):  # noqa: ANN001
        return Response(
            {
                "role": request.user.role,
                "permissions": sorted(capabilities_for(request.user)),
                "matrix": {role: sorted(caps) for role, caps in ROLE_PERMISSIONS.items()},
            }
        )


class UserViewSet(viewsets.ModelViewSet):
    """Administração de usuários, restrita ao perfil admin."""

    queryset = User.objects.all().order_by("first_name", "email")
    serializer_class = UserAdminWriteSerializer
    permission_classes = [IsAdmin]
    http_method_names = ["get", "post", "patch", "put", "delete", "head", "options"]

    def get_serializer_class(self):  # noqa: ANN201
        if self.action == "list" or self.action == "retrieve":
            return UserSerializer
        return UserAdminWriteSerializer

    def perform_update(self, serializer):
        was_active = serializer.instance.is_active
        user = serializer.save()
        if was_active and not user.is_active:
            _deactivate(user, actor=self.request.user)

    def destroy(self, request, *args, **kwargs):  # noqa: ANN002, ANN003
        instance = self.get_object()
        _deactivate(instance, actor=request.user)
        return Response(status=status.HTTP_204_NO_CONTENT)

    @action(detail=True, methods=["post"], url_path="reset-password")
    def reset_password(self, request, pk=None):  # noqa: ANN001
        user = self.get_object()
        serializer = ResetPasswordSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user.set_password(serializer.validated_data["password"])
        user.tokens_invalidated_at = timezone.now()
        user.save(update_fields=["password", "tokens_invalidated_at"])
        return Response({"detail": "Senha redefinida."})

    @action(detail=True, methods=["post"], url_path="deactivate")
    def deactivate(self, request, pk=None):  # noqa: ANN001
        user = self.get_object()
        _deactivate(user, actor=request.user)
        return Response(UserSerializer(user).data)


class ChangePasswordView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request):  # noqa: ANN001
        serializer = ChangePasswordSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        if not request.user.check_password(serializer.validated_data["current_password"]):
            return Response(
                {"detail": "Senha atual incorreta."}, status=status.HTTP_400_BAD_REQUEST
            )
        request.user.set_password(serializer.validated_data["new_password"])
        request.user.tokens_invalidated_at = timezone.now()
        request.user.save(update_fields=["password", "tokens_invalidated_at"])
        return Response({"detail": "Senha alterada."})


def _deactivate(user, actor) -> None:  # noqa: ANN001
    if not user.is_active:
        return
    user.is_active = False
    user.tokens_invalidated_at = timezone.now()
    user.save(update_fields=["is_active", "tokens_invalidated_at"])
    # Import tardio evita ciclo entre apps.
    from apps.maintenance.services import mark_assignee_inactive

    mark_assignee_inactive(user, actor)
