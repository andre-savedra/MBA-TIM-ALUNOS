"""Fixtures compartilhadas dos testes do backend."""

from __future__ import annotations

import pytest
from rest_framework.test import APIClient

from apps.accounts.models import Role, User
from apps.core.testing import PASSWORD, client_for
from apps.inventory.models import Asset, Department, PlantUnit, ProductionLine


@pytest.fixture
def make_user(db):
    def _make(role: str = Role.OPERADOR, email: str | None = None, **extra):
        return User.objects.create_user(
            email=email or f"{role}@cmms.test",
            password=PASSWORD,
            role=role,
            first_name="Usuário",
            last_name=role,
            **extra,
        )

    return _make


@pytest.fixture
def client_for_user():
    return client_for


@pytest.fixture
def admin_client(make_user):
    return client_for(make_user(role=Role.ADMIN, email="admin@cmms.test"))


@pytest.fixture
def analyst_client(make_user):
    return client_for(make_user(role=Role.ANALISTA, email="analista@cmms.test"))


@pytest.fixture
def maintenance_user(make_user):
    return make_user(role=Role.MANUTENCAO, email="manutencao@cmms.test")


@pytest.fixture
def maintenance_client(maintenance_user):
    return client_for(maintenance_user)


@pytest.fixture
def operator_user(make_user):
    return make_user(role=Role.OPERADOR, email="operador@cmms.test")


@pytest.fixture
def operator_client(operator_user):
    return client_for(operator_user)


@pytest.fixture
def plant(db):
    unit = PlantUnit.objects.create(name="Unidade Fabril A", code="UFA")
    department = Department.objects.create(plant_unit=unit, name="Departamento A", code="DA")
    line = ProductionLine.objects.create(department=department, name="Linha A", code="LA")
    asset = Asset.objects.create(line=line, name="Ativo A", code="AT-001")
    return {
        "unit": unit,
        "department": department,
        "line": line,
        "asset": asset,
    }


@pytest.fixture
def api_client():
    return APIClient()
