"""Testes de autenticação JWT, renovação e logout."""

from __future__ import annotations

from datetime import timedelta

import pytest
from django.conf import settings
from rest_framework_simplejwt.tokens import RefreshToken

from apps.accounts.models import BlockedRefreshToken, Role
from apps.core.testing import PASSWORD

pytestmark = pytest.mark.django_db


def login(api_client, email, password=PASSWORD):
    return api_client.post("/api/v1/auth/login/", {"email": email, "password": password})


def test_login_returns_tokens_and_user(api_client, make_user):
    user = make_user(role=Role.ANALISTA)
    response = login(api_client, user.email)
    assert response.status_code == 200
    assert response.data["access"]
    assert response.data["user"]["role"] == Role.ANALISTA
    assert response.data["user"]["email"] == user.email
    assert settings.REFRESH_COOKIE_NAME in response.cookies


def test_login_with_wrong_password_is_rejected(api_client, make_user):
    user = make_user()
    response = login(api_client, user.email, password="senha-errada")
    assert response.status_code == 400
    assert "invalid" in str(response.data).lower() or "inválidos" in str(response.data).lower()


def test_unknown_email_does_not_reveal_existence(api_client, make_user):
    user = make_user()
    wrong_password = api_client.post(
        "/api/v1/auth/login/", {"email": user.email, "password": "errada"}
    )
    unknown_user = api_client.post(
        "/api/v1/auth/login/", {"email": "ninguem@cmms.test", "password": "errada"}
    )
    assert wrong_password.status_code == unknown_user.status_code == 400
    assert "ninguem@cmms.test" not in str(unknown_user.data)


def test_protected_endpoint_without_token_is_401(api_client):
    response = api_client.get("/api/v1/auth/me/")
    assert response.status_code == 401


def test_expired_access_token_is_rejected(api_client, operator_user):
    token = RefreshToken.for_user(operator_user).access_token
    token.set_exp(lifetime=timedelta(seconds=-30))
    api_client.credentials(HTTP_AUTHORIZATION=f"Bearer {token}")
    response = api_client.get("/api/v1/auth/me/")
    assert response.status_code == 401


def test_refresh_rotates_token_and_blocks_the_old_one(api_client, make_user):
    user = make_user()
    login(api_client, user.email)
    old_cookie = api_client.cookies[settings.REFRESH_COOKIE_NAME].value

    first = api_client.post("/api/v1/auth/refresh/", {})
    assert first.status_code == 200
    assert first.data["access"]
    new_cookie = api_client.cookies[settings.REFRESH_COOKIE_NAME].value
    assert new_cookie != old_cookie

    api_client.cookies[settings.REFRESH_COOKIE_NAME] = old_cookie
    second = api_client.post("/api/v1/auth/refresh/", {})
    assert second.status_code == 401
    assert BlockedRefreshToken.objects.filter(user=user).exists()


def test_refresh_without_cookie_is_401(api_client):
    response = api_client.post("/api/v1/auth/refresh/", {})
    assert response.status_code == 401


def test_logout_revokes_refresh_token(api_client, make_user):
    user = make_user()
    login(api_client, user.email)
    access = api_client.cookies[settings.REFRESH_COOKIE_NAME].value
    api_client.credentials(HTTP_AUTHORIZATION=f"Bearer {RefreshToken.for_user(user).access_token}")

    response = api_client.post("/api/v1/auth/logout/")
    assert response.status_code == 204

    api_client.credentials()
    api_client.cookies[settings.REFRESH_COOKIE_NAME] = access
    assert api_client.post("/api/v1/auth/refresh/", {}).status_code == 401


def test_logout_requires_authentication(api_client):
    assert api_client.post("/api/v1/auth/logout/").status_code == 401


def test_deactivated_user_cannot_refresh(api_client, make_user):
    user = make_user()
    login(api_client, user.email)
    user.is_active = False
    user.save(update_fields=["is_active"])

    response = api_client.post("/api/v1/auth/refresh/", {})
    assert response.status_code == 401


def test_me_returns_capabilities(api_client, operator_user):
    api_client.force_authenticate(user=operator_user)
    response = api_client.get("/api/v1/auth/me/")
    assert response.status_code == 200
    assert "orders.create" in response.data["capabilities"]
    assert "orders.assign" not in response.data["capabilities"]
