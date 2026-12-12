from __future__ import annotations

import hmac
import logging

from django.utils import timezone
from rest_framework.authentication import BaseAuthentication
from rest_framework.exceptions import AuthenticationFailed

from apps.api_keys.models import ApiKey, hash_key

logger = logging.getLogger(__name__)

HEADER = "X-API-Key"


class ApiKeyAuthentication(BaseAuthentication):
    """Autentica sistemas terceiros via ``X-API-Key`` com hash + tempo constante."""

    keyword = "Api-Key"

    def authenticate(self, request):  # noqa: ANN001
        raw = request.headers.get(HEADER, "").strip()
        if not raw:
            return None
        try:
            candidate = hash_key(raw)
            key = ApiKey.objects.select_related("service_user").get(key_hash=candidate)
        except ApiKey.DoesNotExist as exc:
            raise AuthenticationFailed("Credencial inválida.") from exc
        if not hmac.compare_digest(key.key_hash, candidate):
            raise AuthenticationFailed("Credencial inválida.")
        if key.is_revoked:
            raise AuthenticationFailed("Credencial revogada.")
        if key.is_expired:
            raise AuthenticationFailed("Credencial expirada.")
        if not key.service_user.is_active:
            raise AuthenticationFailed("Credencial inválida.")
        ApiKey.objects.filter(pk=key.pk).update(last_used_at=timezone.now())
        request.auth_is_api_key = True  # type: ignore[attr-defined]
        # Log sem o valor secreto: somente identificador e prefixo.
        logger.info("API key autenticada id=%s prefix=%s", key.pk, key.prefix)
        return (key.service_user, key)

    def authenticate_header(self, request):  # noqa: ANN001, ARG002
        return self.keyword
