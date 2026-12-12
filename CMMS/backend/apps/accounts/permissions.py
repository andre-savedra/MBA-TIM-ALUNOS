from __future__ import annotations

import logging
from collections.abc import Iterable

from rest_framework.permissions import BasePermission

logger = logging.getLogger(__name__)

# Matriz declarativa: única fonte de verdade das permissões por perfil.
ROLE_PERMISSIONS: dict[str, set[str]] = {
    "admin": {
        "inventory.view",
        "inventory.manage",
        "orders.view",
        "orders.create",
        "orders.transition",
        "orders.manage",
        "orders.assign",
        "orders.close",
        "orders.reopen",
        "orders.cancel",
        "dashboard.view",
        "telemetry.view",
        "telemetry.manage",
        "reports.view",
        "admin.users",
        "admin.apikeys",
        "admin.integrations",
    },
    "analista_manutencao": {
        "inventory.view",
        "inventory.manage",
        "orders.view",
        "orders.create",
        "orders.transition",
        "orders.manage",
        "orders.assign",
        "orders.close",
        "orders.reopen",
        "orders.cancel",
        "dashboard.view",
        "telemetry.view",
        "telemetry.manage",
        "reports.view",
    },
    "manutencao": {
        "inventory.view",
        "orders.view",
        "orders.transition",
        "orders.close",
        "dashboard.view",
        "telemetry.view",
        "reports.view",
    },
    "operador": {
        "inventory.view",
        "orders.view",
        "orders.create",
        "dashboard.view",
        "telemetry.view",
        "reports.view",
    },
}

ALL_CAPABILITIES = set().union(*ROLE_PERMISSIONS.values())


def has_capability(user, capability: str) -> bool:  # noqa: ANN001
    if not getattr(user, "is_authenticated", False):
        return False
    if not getattr(user, "is_active", False):
        return False
    role = getattr(user, "role", "")
    if role not in ROLE_PERMISSIONS:
        logger.warning(
            "Acesso negado: usuário %s sem perfil válido (role=%r) tentou %s",
            getattr(user, "pk", None),
            role,
            capability,
        )
        return False
    return capability in ROLE_PERMISSIONS[role]


def capabilities_for(user) -> Iterable[str]:  # noqa: ANN001
    return ROLE_PERMISSIONS.get(getattr(user, "role", ""), set())


class IsAdmin(BasePermission):
    message = "Apenas administradores podem executar esta operação."

    def has_permission(self, request, view) -> bool:  # noqa: ANN001, ARG002
        return has_capability(request.user, "admin.users")


class HasCapability(BasePermission):
    """Permissão parametrizada por capacidade declarada na view."""

    message = "Seu perfil não possui permissão para esta operação."

    def has_permission(self, request, view) -> bool:  # noqa: ANN001
        capability = getattr(view, "required_capability", None)
        if capability is None:
            return True
        return has_capability(request.user, capability)


def require_capability(capability: str):
    """Fábrica de classes de permissão para uso direto em ``permission_classes``."""

    class _CapabilityPermission(BasePermission):
        message = "Seu perfil não possui permissão para esta operação."

        def has_permission(self, request, view) -> bool:  # noqa: ANN001, ARG002
            return has_capability(request.user, capability)

    _CapabilityPermission.__name__ = f"Has_{capability.replace('.', '_')}"
    return _CapabilityPermission
