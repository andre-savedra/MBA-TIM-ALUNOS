from __future__ import annotations

import pytest
from rest_framework.test import APIClient

from tests.factories import AdminFactory, AnalystFactory, MaintenanceFactory, OperatorFactory


@pytest.fixture
def api_client() -> APIClient:
    return APIClient()


@pytest.fixture
def admin(db):  # noqa: ANN001, ARG001
    return AdminFactory()


@pytest.fixture
def analyst(db):  # noqa: ANN001, ARG001
    return AnalystFactory()


@pytest.fixture
def mechanic(db):  # noqa: ANN001, ARG001
    return MaintenanceFactory()


@pytest.fixture
def operator(db):  # noqa: ANN001, ARG001
    return OperatorFactory()


@pytest.fixture
def auth_client(api_client):  # noqa: ANN001
    def _auth(user):
        api_client.force_authenticate(user=user)
        return api_client

    return _auth
