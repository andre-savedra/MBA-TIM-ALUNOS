from __future__ import annotations

import pytest

pytestmark = pytest.mark.django_db


def test_health_ok(api_client):
    response = api_client.get("/api/v1/health")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"
    assert response.json()["checks"]["database"] == "ok"


def test_health_database_unavailable(api_client, monkeypatch):
    from django.db import connection

    class BrokenCursor:
        def __enter__(self):
            raise RuntimeError("connection refused: password=segredo")

        def __exit__(self, *args):
            return False

    monkeypatch.setattr(connection, "cursor", lambda: BrokenCursor())
    response = api_client.get("/api/v1/health")
    assert response.status_code == 503
    body = response.json()
    assert body["checks"]["database"] == "unavailable"
    assert "segredo" not in str(body)
    assert "password" not in str(body).lower()
