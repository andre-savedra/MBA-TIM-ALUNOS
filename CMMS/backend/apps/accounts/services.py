"""Serviços de autenticação: emissão, rotação e revogação de tokens."""

from __future__ import annotations

from datetime import UTC, datetime

from django.conf import settings
from rest_framework.exceptions import APIException
from rest_framework_simplejwt.exceptions import TokenError
from rest_framework_simplejwt.tokens import RefreshToken

from apps.accounts.models import BlockedRefreshToken, User


class InvalidRefreshToken(APIException):
    """Token de renovação inválido, revogado ou de usuário inativo."""

    status_code = 401
    default_detail = "Token de renovação inválido ou expirado."
    default_code = "invalid_refresh_token"


def issue_tokens(user: User):
    """Cria o par de tokens para o usuário."""
    refresh = RefreshToken.for_user(user)
    return refresh, refresh.access_token


def _expires_at(token: RefreshToken) -> datetime:
    return datetime.fromtimestamp(int(token["exp"]), tz=UTC)


def block_refresh_token(raw_token: str, user: User | None = None, reason: str = "logout") -> None:
    """Registra o ``jti`` de um token de renovação como revogado."""
    try:
        token = RefreshToken(raw_token)
    except TokenError:
        return
    owner = user or User.objects.filter(id=token.get("user_id")).first()
    if owner is None:
        return
    BlockedRefreshToken.objects.get_or_create(
        jti=token["jti"],
        defaults={
            "user": owner,
            "reason": reason,
            "expires_at": _expires_at(token),
        },
    )


def rotate_refresh_token(raw_token: str):
    """Valida o token de renovação e devolve um novo par (rotação com revogação)."""
    try:
        token = RefreshToken(raw_token)
    except TokenError as exc:
        raise InvalidRefreshToken() from exc

    if BlockedRefreshToken.objects.filter(jti=token["jti"]).exists():
        raise InvalidRefreshToken("Token de renovação revogado.")

    user = User.objects.filter(id=token.get("user_id")).first()
    if user is None or not user.is_active:
        raise InvalidRefreshToken("Usuário inexistente ou desativado.")

    block_refresh_token(raw_token, user=user, reason="rotation")
    refresh, access = issue_tokens(user)
    return refresh, access, user


def deactivate_user(user: User, actor: User | None = None) -> int:
    """Desativa o usuário e libera as ordens abertas que estavam com ele."""
    from django.db import transaction

    from apps.maintenance.models import OPEN_STATUSES, MaintenanceOrder
    from apps.maintenance.services import log_event

    with transaction.atomic():
        user.is_active = False
        user.save(update_fields=["is_active"])

        orders = list(
            MaintenanceOrder.objects.filter(assignee=user, status__in=OPEN_STATUSES)
        )
        for order in orders:
            order.assignee = None
            order.save(update_fields=["assignee", "updated_at"])
            log_event(
                order,
                "assigned",
                actor,
                message="Responsável desativado; ordem sem responsável ativo.",
            )
    return len(orders)


def set_refresh_cookie(response, refresh_token) -> None:
    response.set_cookie(
        key=settings.REFRESH_COOKIE_NAME,
        value=str(refresh_token),
        max_age=int(settings.SIMPLE_JWT["REFRESH_TOKEN_LIFETIME"].total_seconds()),
        httponly=True,
        secure=settings.REFRESH_COOKIE_SECURE,
        samesite=settings.REFRESH_COOKIE_SAMESITE,
        path=settings.REFRESH_COOKIE_PATH,
    )


def clear_refresh_cookie(response) -> None:
    response.delete_cookie(
        key=settings.REFRESH_COOKIE_NAME,
        path=settings.REFRESH_COOKIE_PATH,
        samesite=settings.REFRESH_COOKIE_SAMESITE,
    )
