from __future__ import annotations

from rest_framework.permissions import BasePermission

from apps.api_keys.models import ApiKey


class HasApiScope(BasePermission):
    """Exige o escopo declarado em ``view.required_api_scope`` para chaves de API.

    Usuários JWT não são limitados por escopo; continuam sujeitos às permissões
    de perfil aplicadas em conjunto pela view.
    """

    message = "Escopo insuficiente para esta operação."

    def has_permission(self, request, view) -> bool:  # noqa: ANN001
        scope = getattr(view, "required_api_scope", None)
        if scope is None:
            return True
        auth = getattr(request, "auth", None)
        if isinstance(auth, ApiKey):
            return auth.has_scope(scope)
        return True
