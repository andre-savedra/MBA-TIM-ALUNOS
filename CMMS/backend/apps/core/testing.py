"""Utilitários compartilhados entre testes (não é código de produção)."""

from __future__ import annotations

from rest_framework.test import APIClient
from rest_framework_simplejwt.tokens import RefreshToken

PASSWORD = "SenhaForte#2024"


def client_for(user) -> APIClient:
    """Cliente autenticado por token de acesso JWT."""
    client = APIClient()
    access = RefreshToken.for_user(user).access_token
    client.credentials(HTTP_AUTHORIZATION=f"Bearer {access}")
    return client
