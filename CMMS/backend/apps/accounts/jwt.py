from __future__ import annotations

from datetime import UTC, datetime, timedelta

from django.conf import settings
from django.contrib.auth import get_user_model
from rest_framework import status
from rest_framework.exceptions import AuthenticationFailed
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView
from rest_framework_simplejwt.authentication import JWTAuthentication
from rest_framework_simplejwt.serializers import TokenObtainPairSerializer
from rest_framework_simplejwt.tokens import RefreshToken

from apps.accounts.models import BlockedRefreshToken
from apps.accounts.serializers import UserSerializer

User = get_user_model()

REFRESH_COOKIE = "cmms_refresh"
REFRESH_COOKIE_PATH = "/api/v1/auth/"


def refresh_token_lifetime() -> timedelta:
    return settings.SIMPLE_JWT["REFRESH_TOKEN_LIFETIME"]


def set_refresh_cookie(response: Response, raw_refresh: str) -> None:
    response.set_cookie(
        REFRESH_COOKIE,
        raw_refresh,
        max_age=int(refresh_token_lifetime().total_seconds()),
        httponly=True,
        secure=not settings.DEBUG,
        samesite="Strict",
        path=REFRESH_COOKIE_PATH,
    )


def clear_refresh_cookie(response: Response) -> None:
    response.delete_cookie(REFRESH_COOKIE, path=REFRESH_COOKIE_PATH)


def _token_is_blocked(raw: str) -> bool:
    try:
        token = RefreshToken(raw)
    except Exception as exc:  # noqa: BLE001
        raise AuthenticationFailed("Token de renovação inválido ou expirado.") from exc
    if BlockedRefreshToken.objects.filter(jti=token["jti"]).exists():
        raise AuthenticationFailed("Token de renovação revogado.")
    user_id = token.get("user_id")
    user = User.objects.filter(pk=user_id).first()
    if user is None or not user.is_active:
        raise AuthenticationFailed("Usuário inativo ou inexistente.")
    if user.tokens_invalidated_at:
        issued = datetime.fromtimestamp(int(token["iat"]), tz=UTC)
        if issued < user.tokens_invalidated_at:
            raise AuthenticationFailed("Sessão invalidada. Faça login novamente.")
    return True


class EmailTokenObtainPairSerializer(TokenObtainPairSerializer):
    def validate(self, attrs):
        data = super().validate(attrs)
        from apps.accounts.permissions import capabilities_for

        data["user"] = UserSerializer(self.user).data
        data["permissions"] = sorted(capabilities_for(self.user))
        return data


class CookieTokenObtainPairView(APIView):
    permission_classes: list = []
    authentication_classes = [JWTAuthentication]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "login"
    serializer_class = EmailTokenObtainPairSerializer

    def post(self, request):  # noqa: ANN001
        serializer = self.serializer_class(data=request.data, context={"request": request})
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        response = Response(data, status=status.HTTP_200_OK)
        raw_refresh = data.get("refresh", "")
        if raw_refresh:
            set_refresh_cookie(response, raw_refresh)
        return response


class CookieTokenRefreshSerializer:
    """Valida, rotaciona e devolve novo par de tokens."""

    def validate(self, attrs: dict) -> dict:
        raw = attrs.get("refresh") or ""
        if not raw:
            raise AuthenticationFailed("Token de renovação não informado.")
        _token_is_blocked(raw)
        old = RefreshToken(raw)
        user = User.objects.get(pk=old["user_id"])
        # Bloqueia o token anterior (rotação de uso único).
        BlockedRefreshToken.objects.get_or_create(
            jti=old["jti"],
            defaults={"user": user, "reason": "rotation"},
        )
        new_refresh = RefreshToken.for_user(user)
        new_refresh["role"] = user.role
        return {"access": str(new_refresh.access_token), "refresh": str(new_refresh)}


class CookieTokenRefreshView(APIView):
    permission_classes: list = []
    authentication_classes = [JWTAuthentication]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "refresh"
    serializer_class = CookieTokenRefreshSerializer

    def post(self, request):  # noqa: ANN001
        raw = request.data.get("refresh") or request.COOKIES.get(REFRESH_COOKIE, "")
        serializer = self.serializer_class()
        data = serializer.validate({"refresh": raw})
        response = Response(data, status=status.HTTP_200_OK)
        set_refresh_cookie(response, data["refresh"])
        return response


class LogoutView(APIView):
    permission_classes: list = []
    authentication_classes = [JWTAuthentication]

    def post(self, request):  # noqa: ANN001
        raw = request.data.get("refresh") or request.COOKIES.get(REFRESH_COOKIE, "")
        if raw:
            try:
                token = RefreshToken(raw)
                BlockedRefreshToken.objects.get_or_create(
                    jti=token["jti"],
                    defaults={"user_id": token["user_id"], "reason": "logout"},
                )
            except Exception:  # noqa: BLE001
                pass
        response = Response(status=status.HTTP_204_NO_CONTENT)
        clear_refresh_cookie(response)
        return response
