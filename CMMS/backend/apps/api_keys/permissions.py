"""Permissão por escopo de chave de API."""

from __future__ import annotations

from rest_framework.permissions import BasePermission

from apps.api_keys.models import ApiKey


class HasApiScope(BasePermission):
    """Exige que a chave de API possua todos os escopos da view.

    Requisições autenticadas por JWT não são afetadas: o perfil do usuário já
    limita o acesso. A view pode declarar ``required_scopes`` ou implementar
    ``get_required_scopes()`` para variar por ação.
    """

    message = "Escopo insuficiente para esta operação."

    def has_permission(self, request, view) -> bool:
        api_key = request.auth
        if not isinstance(api_key, ApiKey):
            return True

        if hasattr(view, "get_required_scopes"):
            required = set(view.get_required_scopes() or [])
        else:
            required = set(getattr(view, "required_scopes", []) or [])

        if not required:
            return True
        return required.issubset(set(api_key.scopes or []))
