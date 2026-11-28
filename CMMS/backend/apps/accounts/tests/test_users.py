"""Testes da administração de usuários."""

from __future__ import annotations

import pytest

from apps.accounts.models import Role

pytestmark = pytest.mark.django_db


def test_admin_lists_users_without_sensitive_fields(admin_client, make_user):
    make_user(role=Role.OPERADOR, email="op@cmms.test")
    response = admin_client.get("/api/v1/users/")
    assert response.status_code == 200
    body = str(response.data)
    assert "op@cmms.test" in body
    assert "password" not in body
    assert "pbkdf2" not in body


def test_non_admin_cannot_list_users(operator_client):
    assert operator_client.get("/api/v1/users/").status_code == 403


def test_admin_creates_user_and_it_can_login(admin_client, api_client):
    response = admin_client.post(
        "/api/v1/users/",
        {
            "email": "Novo.Usuario@CMms.test",
            "first_name": "Novo",
            "last_name": "Usuário",
            "role": Role.MANUTENCAO,
            "password": "SenhaForte#2024",
        },
    )
    assert response.status_code == 201
    assert response.data["email"] == "novo.usuario@cmms.test"

    login = api_client.post(
        "/api/v1/auth/login/", {"email": "novo.usuario@cmms.test", "password": "SenhaForte#2024"}
    )
    assert login.status_code == 200


def test_duplicate_email_is_rejected(admin_client, make_user):
    make_user(email="repetido@cmms.test")
    response = admin_client.post(
        "/api/v1/users/",
        {"email": "REPETIDO@cmms.test", "role": Role.OPERADOR, "password": "SenhaForte#2024"},
    )
    assert response.status_code == 400
    assert "email" in response.data


def test_weak_password_is_rejected(admin_client):
    response = admin_client.post(
        "/api/v1/users/", {"email": "fraco@cmms.test", "role": Role.OPERADOR, "password": "123"}
    )
    assert response.status_code == 400


def test_deactivation_revokes_access(admin_client, api_client, make_user):
    user = make_user(email="desativar@cmms.test")
    login = api_client.post(
        "/api/v1/auth/login/", {"email": user.email, "password": "SenhaForte#2024"}
    )
    access = login.data["access"]
    refresh_cookie = api_client.cookies["cmms_refresh"].value

    assert admin_client.delete(f"/api/v1/users/{user.id}/").status_code == 204

    api_client.credentials(HTTP_AUTHORIZATION=f"Bearer {access}")
    assert api_client.get("/api/v1/auth/me/").status_code == 401

    api_client.credentials()
    api_client.cookies["cmms_refresh"] = refresh_cookie
    assert api_client.post("/api/v1/auth/refresh/", {}).status_code == 401


def test_admin_cannot_deactivate_self(admin_client, make_user):
    admin = make_user(role=Role.ADMIN, email="self@cmms.test")
    from apps.core.testing import client_for

    client = client_for(admin)
    response = client.delete(f"/api/v1/users/{admin.id}/")
    assert response.status_code == 400


def test_admin_resets_password(admin_client, make_user, api_client):
    user = make_user(email="reset@cmms.test")
    response = admin_client.post(
        f"/api/v1/users/{user.id}/set-password/", {"new_password": "OutraSenha#2024"}
    )
    assert response.status_code == 200
    assert (
        api_client.post(
            "/api/v1/auth/login/", {"email": user.email, "password": "OutraSenha#2024"}
        ).status_code
        == 200
    )


def test_reactivate_user(admin_client, make_user):
    user = make_user(email="volta@cmms.test", is_active=False)
    response = admin_client.post(f"/api/v1/users/{user.id}/activate/")
    assert response.status_code == 200
    assert response.data["is_active"] is True


def test_profile_cannot_change_role(operator_client, operator_user):
    response = operator_client.patch(
        "/api/v1/auth/me/", {"role": Role.ADMIN, "first_name": "Alterado"}
    )
    assert response.status_code == 200
    operator_user.refresh_from_db()
    assert operator_user.role == Role.OPERADOR
    assert operator_user.first_name == "Alterado"
