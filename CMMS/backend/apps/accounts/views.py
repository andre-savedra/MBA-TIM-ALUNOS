"""Endpoints de autenticação e administração de usuários."""

from __future__ import annotations

from django.conf import settings
from django.db.models import Q
from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.models import Role, User
from apps.accounts.permissions import IsAdminRole, IsAnalystRole
from apps.accounts.serializers import (
    LoginSerializer,
    SetPasswordSerializer,
    UserCreateSerializer,
    UserProfileSerializer,
    UserSerializer,
    UserUpdateSerializer,
)
from apps.accounts.services import (
    clear_refresh_cookie,
    deactivate_user,
    issue_tokens,
    rotate_refresh_token,
    set_refresh_cookie,
)


class LoginView(APIView):
    """Autentica por e-mail/senha e entrega o refresh em cookie httpOnly."""

    permission_classes = [AllowAny]
    authentication_classes: list = []

    def post(self, request):
        serializer = LoginSerializer(data=request.data, context={"request": request})
        serializer.is_valid(raise_exception=True)
        user = serializer.validated_data["user"]
        refresh, access = issue_tokens(user)
        response = Response({"access": str(access), "user": UserSerializer(user).data})
        set_refresh_cookie(response, refresh)
        return response


class RefreshView(APIView):
    """Renova o token de acesso a partir do cookie (ou do corpo, para terceiros)."""

    permission_classes = [AllowAny]
    authentication_classes: list = []

    def post(self, request):
        raw_token = request.COOKIES.get(settings.REFRESH_COOKIE_NAME) or request.data.get(
            "refresh"
        )
        if not raw_token:
            return Response(
                {"detail": "Token de renovação ausente."}, status=status.HTTP_401_UNAUTHORIZED
            )
        refresh, access, user = rotate_refresh_token(raw_token)
        response = Response({"access": str(access), "user": UserSerializer(user).data})
        set_refresh_cookie(response, refresh)
        return response


class LogoutView(APIView):
    """Revoga o token de renovação corrente e remove o cookie."""

    permission_classes = [IsAuthenticated]

    def post(self, request):
        raw_token = request.COOKIES.get(settings.REFRESH_COOKIE_NAME) or request.data.get(
            "refresh"
        )
        if raw_token:
            from apps.accounts.services import block_refresh_token

            block_refresh_token(raw_token, user=request.user, reason="logout")
        response = Response(status=status.HTTP_204_NO_CONTENT)
        clear_refresh_cookie(response)
        return response


class MeView(APIView):
    """Dados do usuário autenticado."""

    permission_classes = [IsAuthenticated]

    def get(self, request):
        return Response(UserSerializer(request.user).data)

    def patch(self, request):
        serializer = UserProfileSerializer(request.user, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return Response(serializer.data)


class AssignableUsersView(APIView):
    """Usuários que podem receber ordens (visão de analista/manutenção)."""

    permission_classes = [IsAnalystRole]

    def get(self, request):
        users = User.objects.filter(
            is_active=True,
            role__in=[Role.MANUTENCAO, Role.ANALISTA, Role.ADMIN],
        ).order_by("first_name", "email")
        return Response(
            [
                {
                    "id": user.id,
                    "email": user.email,
                    "full_name": user.full_name,
                    "role": user.role,
                }
                for user in users
            ]
        )


class AdminUserViewSet(viewsets.ModelViewSet):
    """CRUD administrativo de usuários (somente perfil admin)."""

    permission_classes = [IsAdminRole]
    search_fields = ["email", "first_name", "last_name"]

    def get_queryset(self):
        queryset = User.objects.all().order_by("first_name", "email")
        role = self.request.query_params.get("role")
        if role:
            queryset = queryset.filter(role=role)
        is_active = self.request.query_params.get("is_active")
        if is_active in {"true", "false"}:
            queryset = queryset.filter(is_active=is_active == "true")
        search = self.request.query_params.get("search")
        if search:
            queryset = queryset.filter(
                Q(email__icontains=search)
                | Q(first_name__icontains=search)
                | Q(last_name__icontains=search)
            )
        return queryset

    def get_serializer_class(self):
        if self.action == "create":
            return UserCreateSerializer
        if self.action in {"update", "partial_update"}:
            return UserUpdateSerializer
        return UserSerializer

    def destroy(self, request, *args, **kwargs):
        user = self.get_object()
        if user == request.user:
            return Response(
                {"detail": "Você não pode desativar a própria conta."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        deactivate_user(user, actor=request.user)
        return Response(status=status.HTTP_204_NO_CONTENT)

    @action(detail=True, methods=["post"], url_path="set-password")
    def set_password(self, request, pk=None):
        user = self.get_object()
        serializer = SetPasswordSerializer(
            data=request.data, context={"user": user, "request": request}
        )
        serializer.is_valid(raise_exception=True)
        user.set_password(serializer.validated_data["new_password"])
        user.save(update_fields=["password"])
        return Response({"detail": "Senha atualizada."})

    @action(detail=True, methods=["post"], url_path="activate")
    def activate(self, request, pk=None):
        user = self.get_object()
        user.is_active = True
        user.save(update_fields=["is_active"])
        return Response(UserSerializer(user).data)
