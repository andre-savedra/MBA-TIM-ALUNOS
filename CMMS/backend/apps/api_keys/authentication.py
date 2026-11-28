"""Autenticação de sistemas terceiros por chave de API."""

from __future__ import annotations

import hmac

from django.utils import timezone
from rest_framework.authentication import BaseAuthentication
from rest_framework.exceptions import AuthenticationFailed

from apps.api_keys.models import ApiKey, hash_key

HEADER = "X-API-Key"


class ApiKeyAuthentication(BaseAuthentication):
    """Autentica pelo cabeçalho ``X-API-Key``.

    O valor completo nunca é armazenado: apenas o SHA-256. A comparação é feita
    em tempo constante para não vazar informação por tempo de resposta.
    """

    def authenticate(self, request):
        raw_key = request.headers.get(HEADER) or request.META.get("HTTP_X_API_KEY")
        if not raw_key:
            return None
        if "." not in raw_key:
            raise AuthenticationFailed("Chave de API inválida.")

        prefix, _ = raw_key.split(".", 1)
        api_key = (
            ApiKey.objects.select_related("service_user").filter(prefix=prefix).first()
        )
        if api_key is None:
            raise AuthenticationFailed("Chave de API inválida.")
        if not hmac.compare_digest(api_key.key_hash, hash_key(raw_key)):
            raise AuthenticationFailed("Chave de API inválida.")
        if api_key.is_revoked:
            raise AuthenticationFailed("Chave de API revogada.")
        if api_key.is_expired:
            raise AuthenticationFailed("Chave de API expirada.")
        if not api_key.service_user.is_active:
            raise AuthenticationFailed("Usuário de serviço desativado.")

        ApiKey.objects.filter(pk=api_key.pk).update(last_used_at=timezone.now())
        return api_key.service_user, api_key

    def authenticate_header(self, request) -> str:
        return HEADER
