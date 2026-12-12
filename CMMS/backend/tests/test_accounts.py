from __future__ import annotations

import pytest
from rest_framework.test import APIClient

from apps.accounts.models import BlockedRefreshToken
from tests.factories import DEFAULT_PASSWORD, OperatorFactory, UserFactory

pytestmark = pytest.mark.django_db


def login(email: str, password: str = DEFAULT_PASSWORD):
    client = APIClient()
    return client.post(
        "/api/v1/auth/jwt/create/",
        {"email": email, "password": password},
        format="json",
    )


def test_login_valido_devolve_tokens_e_perfil(operator):
    response = login(operator.email)
    assert response.status_code == 200
    body = response.json()
    assert body["access"]
    assert body["refresh"]
    assert body["user"]["role"] == "operador"
    assert "password" not in body["user"]
    assert "permissions" in body


def test_login_credenciais_invalidas(operator):
    response = login(operator.email, "senha-errada")
    assert response.status_code == 401
    assert "senha-errada" not in response.content.decode()


def test_requisicao_sem_token_responde_401(api_client):
    response = api_client.get("/api/v1/accounts/me/")
    assert response.status_code == 401
    assert "email" not in response.json()


def test_token_expirado_nao_acessa(api_client, operator):
    from rest_framework_simplejwt.tokens import AccessToken

    token = AccessToken.for_user(operator)
    token.set_exp(lifetime=-__import__("datetime").timedelta(seconds=1))
    api_client.credentials(HTTP_AUTHORIZATION=f"Bearer {token}")
    response = api_client.get("/api/v1/accounts/me/")
    assert response.status_code == 401


def test_refresh_rotaciona_e_bloqueia_anterior(operator):
    tokens = login(operator.email).json()
    client = APIClient()
    response = client.post(
        "/api/v1/auth/jwt/refresh/", {"refresh": tokens["refresh"]}, format="json"
    )
    assert response.status_code == 200
    rotated = response.json()
    assert rotated["access"]
    assert rotated["refresh"] != tokens["refresh"]
    assert BlockedRefreshToken.objects.filter(reason="rotation").exists()
    reused = client.post("/api/v1/auth/jwt/refresh/", {"refresh": tokens["refresh"]}, format="json")
    assert reused.status_code == 401


def test_logout_invalida_refresh(operator):
    tokens = login(operator.email).json()
    client = APIClient()
    response = client.post(
        "/api/v1/auth/jwt/logout/", {"refresh": tokens["refresh"]}, format="json"
    )
    assert response.status_code == 204
    refreshed = client.post(
        "/api/v1/auth/jwt/refresh/", {"refresh": tokens["refresh"]}, format="json"
    )
    assert refreshed.status_code == 401


def test_perfil_secoes_por_role(api_client, operator):
    api_client.force_authenticate(user=operator)
    response = api_client.get("/api/v1/accounts/permissions/")
    assert response.status_code == 200
    assert "orders.create" in response.json()["permissions"]
    assert "admin.users" not in response.json()["permissions"]


def test_usuario_sem_perfil_recebe_403(api_client):
    user = UserFactory(role="")
    api_client.force_authenticate(user=user)
    response = api_client.get("/api/v1/inventory/plant-units/")
    assert response.status_code == 403


def test_admin_lista_usuarios_sem_dados_sensiveis(auth_client, admin):
    client = auth_client(admin)
    response = client.get("/api/v1/accounts/users/")
    assert response.status_code == 200
    body = response.json()
    assert body["count"] == 1
    item = body["results"][0]
    assert set(item) >= {"id", "email", "role", "is_active"}
    assert "password" not in item
    assert "tokens_invalidated_at" not in item


def test_nao_admin_nao_gerencia_usuarios(auth_client, operator):
    client = auth_client(operator)
    assert client.get("/api/v1/accounts/users/").status_code == 403
    assert (
        client.post(
            "/api/v1/accounts/users/",
            {"email": "x@x.com", "role": "operador", "password": DEFAULT_PASSWORD},
            format="json",
        ).status_code
        == 403
    )


def test_admin_cria_usuario_e_email_duplicado(auth_client, admin):
    client = auth_client(admin)
    payload = {
        "email": "novo@cmms.local",
        "first_name": "Novo",
        "role": "manutencao",
        "password": DEFAULT_PASSWORD,
    }
    created = client.post("/api/v1/accounts/users/", payload, format="json")
    assert created.status_code == 201, created.content
    assert login("novo@cmms.local").status_code == 200
    duplicated = client.post("/api/v1/accounts/users/", payload, format="json")
    assert duplicated.status_code == 400
    assert "e-mail" in str(duplicated.json()).lower() or "email" in str(duplicated.json()).lower()


def test_senha_fraca_rejeitada(auth_client, admin):
    client = auth_client(admin)
    response = client.post(
        "/api/v1/accounts/users/",
        {"email": "fraco@cmms.local", "role": "operador", "password": "123"},
        format="json",
    )
    assert response.status_code == 400


def test_desativacao_invalida_refresh_e_login(auth_client, admin):
    user = OperatorFactory()
    tokens = login(user.email).json()
    client = auth_client(admin)
    response = client.post(f"/api/v1/accounts/users/{user.id}/deactivate/")
    assert response.status_code == 200
    assert response.json()["is_active"] is False
    refreshed = APIClient().post(
        "/api/v1/auth/jwt/refresh/", {"refresh": tokens["refresh"]}, format="json"
    )
    assert refreshed.status_code == 401
    assert login(user.email).status_code == 401


def test_cadastro_publico_esta_bloqueado(api_client):
    response = api_client.post(
        "/api/v1/auth/users/",
        {"email": "intruso@x.com", "password": DEFAULT_PASSWORD, "role": "admin"},
        format="json",
    )
    assert response.status_code in {401, 403}
    assert not UserFactory._meta.model.objects.filter(email="intruso@x.com").exists()


def test_diretorio_de_responsaveis(auth_client, analyst, operator, mechanic):
    allowed = auth_client(analyst).get("/api/v1/accounts/directory/")
    assert allowed.status_code == 200
    assert any(item["id"] == str(mechanic.id) for item in allowed.json())
    denied = auth_client(operator).get("/api/v1/accounts/directory/")
    assert denied.status_code == 403


def test_redefinir_senha_revoga_sessoes(auth_client, admin):
    user = OperatorFactory()
    tokens = login(user.email).json()
    client = auth_client(admin)
    response = client.post(
        f"/api/v1/accounts/users/{user.id}/reset-password/",
        {"password": "OutraSenha#456"},
        format="json",
    )
    assert response.status_code == 200
    refreshed = APIClient().post(
        "/api/v1/auth/jwt/refresh/", {"refresh": tokens["refresh"]}, format="json"
    )
    assert refreshed.status_code == 401
    assert login(user.email, "OutraSenha#456").status_code == 200
