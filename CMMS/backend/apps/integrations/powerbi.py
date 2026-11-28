"""Cliente do Power BI: token de aplicativo e embed token."""

from __future__ import annotations

import time

import requests
from django.conf import settings
from rest_framework.exceptions import APIException, ValidationError


class PowerBiNotConfigured(APIException):
    status_code = 503
    default_detail = "Power BI não configurado. Procure um administrador."
    default_code = "powerbi_not_configured"


class PowerBiUnavailable(APIException):
    status_code = 502
    default_detail = "Não foi possível obter o relatório no Power BI."
    default_code = "powerbi_unavailable"


_token_cache: dict[str, tuple[str, float]] = {}


def is_configured() -> bool:
    return bool(
        settings.POWERBI_TENANT_ID
        and settings.POWERBI_CLIENT_ID
        and settings.POWERBI_CLIENT_SECRET
    )


def get_access_token() -> str:
    """Token de aplicativo via client credentials, com cache em memória."""
    if not is_configured():
        raise PowerBiNotConfigured()

    cached = _token_cache.get("app")
    if cached and cached[1] > time.time() + 60:
        return cached[0]

    url = f"{settings.POWERBI_AUTHORITY_URL}/{settings.POWERBI_TENANT_ID}/oauth2/v2.0/token"
    try:
        response = requests.post(
            url,
            data={
                "grant_type": "client_credentials",
                "client_id": settings.POWERBI_CLIENT_ID,
                "client_secret": settings.POWERBI_CLIENT_SECRET,
                "scope": "https://analysis.windows.net/powerbi/api/.default",
            },
            timeout=15,
        )
        response.raise_for_status()
        payload = response.json()
    except requests.RequestException as exc:
        raise PowerBiUnavailable() from exc

    token = payload.get("access_token")
    if not token:
        raise PowerBiUnavailable()
    expires_at = time.time() + int(payload.get("expires_in", 3600))
    _token_cache["app"] = (token, expires_at)
    return token


def generate_embed_token(report) -> dict:
    """Gera o token de incorporação do relatório informado."""
    if not is_configured():
        raise PowerBiNotConfigured()

    cache_key = f"report:{report.id}"
    cached = _token_cache.get(cache_key)
    if cached and cached[1] > time.time() + 60:
        return cached[0]

    access_token = get_access_token()
    url = (
        f"{settings.POWERBI_API_URL}/groups/{report.workspace_id}"
        f"/reports/{report.report_id}/GenerateToken"
    )
    try:
        response = requests.post(
            url,
            headers={"Authorization": f"Bearer {access_token}"},
            json={"accessLevel": "View"},
            timeout=20,
        )
        response.raise_for_status()
        payload = response.json()
    except requests.RequestException as exc:
        raise PowerBiUnavailable() from exc

    embed_token = payload.get("token")
    if not embed_token:
        raise PowerBiUnavailable()

    data = {
        "embed_url": (
            f"https://app.powerbi.com/reportEmbed?reportId={report.report_id}"
            f"&groupId={report.workspace_id}"
        ),
        "embed_token": embed_token,
        "expiration": payload.get("expiration"),
        "report_id": report.report_id,
        "workspace_id": report.workspace_id,
    }
    _token_cache[cache_key] = (data, time.time() + 3000)
    return data


def validate_credentials() -> None:
    if not is_configured():
        raise ValidationError(
            {
                "detail": "Configure POWERBI_TENANT_ID, POWERBI_CLIENT_ID e "
                "POWERBI_CLIENT_SECRET para habilitar relatórios."
            }
        )
