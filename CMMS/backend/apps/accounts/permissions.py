"""Perfis, matriz de permissões e classes de autorização do DRF."""

from __future__ import annotations

from rest_framework.permissions import SAFE_METHODS, BasePermission

from apps.accounts.models import Role

ADMIN = Role.ADMIN
ANALISTA = Role.ANALISTA
MANUTENCAO = Role.MANUTENCAO
OPERADOR = Role.OPERADOR

# Capacidades de alto nível. A interface e a API consultam a mesma matriz,
# evitando divergência entre o que aparece na tela e o que é permitido.
CAPABILITIES: dict[str, set[str]] = {
    "inventory.view": {ADMIN, ANALISTA, MANUTENCAO, OPERADOR},
    "inventory.manage": {ADMIN, ANALISTA},
    "orders.view": {ADMIN, ANALISTA, MANUTENCAO, OPERADOR},
    "orders.create": {ADMIN, ANALISTA, MANUTENCAO, OPERADOR},
    "orders.progress": {ADMIN, ANALISTA, MANUTENCAO},
    "orders.assign": {ADMIN, ANALISTA},
    "orders.close": {ADMIN, ANALISTA},
    "orders.cancel": {ADMIN, ANALISTA},
    "orders.reopen": {ADMIN, ANALISTA},
    "dashboard.view": {ADMIN, ANALISTA, MANUTENCAO, OPERADOR},
    "dashboard.export": {ADMIN, ANALISTA, MANUTENCAO, OPERADOR},
    "telemetry.view": {ADMIN, ANALISTA, MANUTENCAO, OPERADOR},
    "telemetry.manage": {ADMIN, ANALISTA},
    "powerbi.view": {ADMIN, ANALISTA, MANUTENCAO},
    "powerbi.manage": {ADMIN},
    "admin.users": {ADMIN},
    "admin.apikeys": {ADMIN},
    "admin.mcp": {ADMIN},
}


def has_capability(user, capability: str) -> bool:
    if not user or not getattr(user, "is_authenticated", False):
        return False
    if not getattr(user, "is_active", False):
        return False
    return user.role in CAPABILITIES.get(capability, set())


def capabilities_for(user) -> list[str]:
    return sorted(cap for cap in CAPABILITIES if has_capability(user, cap))


class CapabilityPermission(BasePermission):
    """Permissão baseada em uma capacidade; configure ``capability`` na subclasse."""

    capability: str = ""
    message = "Você não tem permissão para executar esta operação."

    def has_permission(self, request, view) -> bool:
        capability = getattr(view, "capability", None) or self.capability
        if not capability:
            return bool(request.user and request.user.is_authenticated)
        if request.method in SAFE_METHODS and getattr(view, "safe_capability", None):
            capability = view.safe_capability
        return has_capability(request.user, capability)


class IsAdminRole(BasePermission):
    message = "Apenas administradores podem executar esta operação."

    def has_permission(self, request, view) -> bool:
        return bool(
            request.user and request.user.is_authenticated and request.user.is_admin_role
        )


class IsAnalystRole(BasePermission):
    """Administrador ou analista de manutenção."""

    message = "Apenas analistas de manutenção podem executar esta operação."

    def has_permission(self, request, view) -> bool:
        return bool(
            request.user and request.user.is_authenticated and request.user.is_analyst_role
        )


class IsMaintenanceOrHigher(BasePermission):
    """Administrador, analista ou manutenção."""

    message = "Apenas a equipe de manutenção pode executar esta operação."

    def has_permission(self, request, view) -> bool:
        role = getattr(request.user, "role", None)
        return bool(
            request.user
            and request.user.is_authenticated
            and role in {ADMIN, ANALISTA, MANUTENCAO}
        )
