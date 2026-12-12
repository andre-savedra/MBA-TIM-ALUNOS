"""Cliente server-side do Power BI (service principal + embed token)."""

from __future__ import annotations

import logging
import threading
from datetime import UTC, datetime, timedelta

import requests
from django.conf import settings
from django.utils import timezone

logger = logging.getLogger(__name__)

POWERBI_SCOPE = "https://analysis.windows.net/powerbi/api/.default"


class PowerBiNotConfigured(Exception):
    """Faltam variáveis de ambiente obrigatórias do Power BI."""


class PowerBiError(Exception):
    """Falha ao falar com o Power BI, sem expor detalhes sensíveis."""


class PowerBiClient:
    _lock = threading.Lock()
    _app_token: dict | None = None
    _embed_cache: dict[str, dict] = {}

    def __init__(self) -> None:
        self.tenant_id = settings.POWERBI_TENANT_ID
        self.client_id = settings.POWERBI_CLIENT_ID
        self.client_secret = settings.POWERBI_CLIENT_SECRET
        self.api_base = settings.POWERBI_API_BASE.rstrip("/")
        self.authority = settings.POWERBI_AUTHORITY.rstrip("/")

    @property
    def configured(self) -> bool:
        return bool(self.tenant_id and self.client_id and self.client_secret)

    def _require_config(self) -> None:
        if not self.configured:
            raise PowerBiNotConfigured("Credenciais do Power BI não configuradas no servidor.")

    def _get_app_token(self) -> str:
        self._require_config()
        now = timezone.now()
        with self._lock:
            cached = self._app_token
            if cached and cached["expires_at"] > now + timedelta(seconds=60):
                return cached["token"]
        url = f"{self.authority}/{self.tenant_id}/oauth2/v2.0/token"
        try:
            response = requests.post(
                url,
                data={
                    "grant_type": "client_credentials",
                    "client_id": self.client_id,
                    "client_secret": self.client_secret,
                    "scope": POWERBI_SCOPE,
                },
                timeout=15,
            )
        except requests.RequestException as exc:
            logger.warning("Falha de rede ao obter token do Power BI: %s", exc)
            raise PowerBiError("Não foi possível autenticar no Power BI.") from exc
        if response.status_code >= 400:
            logger.warning("Power BI recusou autenticação: HTTP %s", response.status_code)
            raise PowerBiError("Credenciais do Power BI recusadas.")
        data = response.json()
        token = data.get("access_token")
        if not token:
            raise PowerBiError("Resposta de autenticação do Power BI inválida.")
        expires_at = now + timedelta(seconds=int(data.get("expires_in", 3600)))
        with self._lock:
            PowerBiClient._app_token = {"token": token, "expires_at": expires_at}
        return token

    def get_embed_token(self, report) -> dict:  # noqa: ANN001
        self._require_config()
        cache_key = f"{report.workspace_id}:{report.report_id}"
        now = timezone.now()
        with self._lock:
            cached = self._embed_cache.get(cache_key)
            if cached and cached["expires_at"] > now + timedelta(seconds=60):
                return cached["payload"]
        access_token = self._get_app_token()
        url = (
            f"{self.api_base}/groups/{report.workspace_id}/reports/{report.report_id}/GenerateToken"
        )
        try:
            response = requests.post(
                url,
                headers={"Authorization": f"Bearer {access_token}"},
                json={"accessLevel": "View"},
                timeout=20,
            )
        except requests.RequestException as exc:
            logger.warning("Falha de rede ao gerar embed token: %s", exc)
            raise PowerBiError("Power BI indisponível no momento.") from exc
        if response.status_code >= 400:
            logger.warning("Power BI recusou geração de token: HTTP %s", response.status_code)
            raise PowerBiError("Não foi possível gerar o token de incorporação.")
        data = response.json()
        embed_token = data.get("token")
        if not embed_token:
            raise PowerBiError("Resposta de embed token inválida.")
        expiration_raw = data.get("expiration")
        try:
            expiration = datetime.fromisoformat(str(expiration_raw).replace("Z", "+00:00"))
        except ValueError:
            expiration = now + timedelta(minutes=55)
        if timezone.is_naive(expiration):
            expiration = expiration.replace(tzinfo=UTC)
        embed_url = (
            "https://app.powerbi.com/reportEmbed"
            f"?reportId={report.report_id}&groupId={report.workspace_id}&autoAuth=true"
        )
        payload = {
            "embed_url": embed_url,
            "embed_token": embed_token,
            "expiration": expiration.isoformat(),
        }
        with self._lock:
            PowerBiClient._embed_cache[cache_key] = {
                "expires_at": expiration,
                "payload": payload,
            }
        return payload

    @classmethod
    def clear_cache(cls) -> None:
        with cls._lock:
            cls._app_token = None
            cls._embed_cache = {}
