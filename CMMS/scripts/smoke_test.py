#!/usr/bin/env python3
"""Smoke test ponta a ponta do CMMS-SENAI.

Requer backend no ar e `seed_demo` executado. Rode a partir de `backend/`:
    uv run python ../scripts/smoke_test.py

Variáveis: BASE_URL, ADMIN_EMAIL, ADMIN_PASSWORD.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
from datetime import date, datetime, timedelta
from pathlib import Path

import requests

BASE_URL = os.environ.get("BASE_URL", "http://127.0.0.1:8000").rstrip("/")
API = f"{BASE_URL}/api/v1"
ADMIN_EMAIL = os.environ.get("ADMIN_EMAIL", "admin@cmms.local")
ADMIN_PASSWORD = os.environ.get("ADMIN_PASSWORD", "Admin@12345")
REPO = Path(__file__).resolve().parent.parent
BACKEND = REPO / "backend"
SUFFIX = datetime.now().strftime("%H%M%S")


def check(response: requests.Response, label: str, expected: int | tuple[int, ...] = 200):
    allowed = expected if isinstance(expected, tuple) else (expected,)
    if response.status_code not in allowed:
        raise SystemExit(
            f"[FALHOU] {label}: HTTP {response.status_code}\n{response.text[:800]}"
        )
    print(f"[ok] {label}")
    return response


def main() -> None:
    session = requests.Session()
    check(session.get(f"{API}/health"), "health check")

    login = check(
        session.post(
            f"{API}/auth/jwt/create/",
            json={"email": ADMIN_EMAIL, "password": ADMIN_PASSWORD},
        ),
        "login admin",
    ).json()
    session.headers["Authorization"] = f"Bearer {login['access']}"

    unit = check(
        session.post(
            f"{API}/inventory/plant-units/",
            json={"name": f"Unidade Smoke {SUFFIX}", "code": f"SMK-U-{SUFFIX}"},
        ),
        "criar unidade",
        201,
    ).json()
    department = check(
        session.post(
            f"{API}/inventory/departments/",
            json={
                "name": "Departamento Smoke",
                "code": f"SMK-D-{SUFFIX}",
                "plant_unit": unit["id"],
            },
        ),
        "criar departamento",
        201,
    ).json()
    line = check(
        session.post(
            f"{API}/inventory/lines/",
            json={
                "name": "Linha Smoke",
                "code": f"SMK-L-{SUFFIX}",
                "department": department["id"],
            },
        ),
        "criar linha",
        201,
    ).json()
    asset = check(
        session.post(
            f"{API}/inventory/assets/",
            json={
                "name": "Ativo Smoke",
                "code": f"SMK-A-{SUFFIX}",
                "line": line["id"],
            },
        ),
        "criar ativo",
        201,
    ).json()
    check(
        session.post(
            f"{API}/inventory/assets/",
            json={
                "name": "Subativo Smoke",
                "code": f"SMK-S-{SUFFIX}",
                "parent": asset["id"],
            },
        ),
        "criar subativo",
        201,
    )

    order = check(
        session.post(
            f"{API}/orders/",
            json={
                "asset": asset["id"],
                "description": "Ordem criada pelo smoke test",
                "priority": "alta",
                "status": "aberta",
                "due_date": (date.today() + timedelta(days=5)).isoformat(),
            },
        ),
        "criar ordem",
        201,
    ).json()
    check(session.post(f"{API}/orders/{order['id']}/start/", json={}), "iniciar ordem")
    closed = check(
        session.post(
            f"{API}/orders/{order['id']}/close/",
            json={"executed_service": "Serviço do smoke test", "hours_worked": 1.0},
        ),
        "encerrar ordem",
    ).json()
    assert closed["status"] == "encerrada"

    dashboard = check(
        session.get(f"{API}/orders/", params={"plant_unit": unit["id"]}), "dashboard filtrado"
    ).json()
    assert dashboard["count"] >= 1
    assert dashboard["summary"]["open_total"] >= 0

    export = check(
        session.get(f"{API}/orders/export/", params={"plant_unit": unit["id"]}),
        "export CSV",
    )
    content = export.content.decode("utf-8")
    assert content.startswith("\ufeff"), "CSV sem BOM"
    assert "numero;ativo;unidade_fabril;linha" in content.splitlines()[0]

    source = check(
        session.post(
            f"{API}/telemetry/sources/",
            json={
                "asset": asset["id"],
                "topic": f"smoke/{SUFFIX}",
                "expected_variables": ["temperatura"],
                "inactivity_limit_minutes": 30,
            },
        ),
        "criar fonte de telemetria",
        201,
    ).json()

    python = sys.executable
    ingest = subprocess.run(
        [
            python,
            "manage.py",
            "ingest_sample",
            "--topic",
            source["topic"],
            "--payload",
            '{"temperatura": 71.5, "motor": {"rpm": 1760}, "extra": {"ok": true}}',
        ],
        cwd=BACKEND,
        capture_output=True,
        text=True,
        check=False,
    )
    if ingest.returncode != 0:
        raise SystemExit(f"[FALHOU] ingestão de amostra:\n{ingest.stdout}\n{ingest.stderr}")
    print("[ok] ingestão de amostra")

    latest = check(
        session.get(f"{API}/telemetry/sources/{source['id']}/latest/"), "telemetria latest"
    ).json()
    assert latest["latest_payload"]["temperatura"] == 71.5
    assert latest["latest_payload"]["extra"]["ok"] is True

    users = check(
        session.get(f"{API}/accounts/users/", params={"page_size": 200}), "listar usuários"
    ).json()["results"]
    service = next((user for user in users if user["email"] == "ia-servico@cmms.local"), None)
    if service is None:
        service = check(
            session.post(
                f"{API}/accounts/users/",
                json={
                    "email": "ia-servico@cmms.local",
                    "first_name": "IA",
                    "last_name": "Serviço",
                    "role": "analista_manutencao",
                    "password": "Servico@12345",
                    "is_service_account": True,
                },
            ),
            "criar usuário de serviço",
            201,
        ).json()
    key = check(
        session.post(
            f"{API}/api-keys/",
            json={
                "name": f"Smoke MCP {SUFFIX}",
                "service_user": service["id"],
                "scopes": ["inventory:read", "orders:read"],
            },
        ),
        "emitir chave de API",
        201,
    ).json()

    check(
        session.patch(
            f"{API}/integrations/mcp/settings/",
            json={"enabled": True, "write_enabled": False, "service_user": service["id"]},
        ),
        "habilitar MCP",
    )

    mcp_headers = {"X-API-Key": key["key"], "Content-Type": "application/json"}
    check(
        requests.post(
            f"{BASE_URL}/mcp",
            headers=mcp_headers,
            json={"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}},
        ),
        "MCP initialize",
    )
    tools = check(
        requests.post(
            f"{BASE_URL}/mcp",
            headers=mcp_headers,
            json={"jsonrpc": "2.0", "id": 2, "method": "tools/list"},
        ),
        "MCP tools/list",
    ).json()
    assert len(tools["result"]["tools"]) == 5
    call = check(
        requests.post(
            f"{BASE_URL}/mcp",
            headers=mcp_headers,
            json={
                "jsonrpc": "2.0",
                "id": 3,
                "method": "tools/call",
                "params": {"name": "list_assets", "arguments": {"query": "Smoke"}},
            },
        ),
        "MCP tools/call",
    ).json()
    assert call["result"]["isError"] is False
    print("[ok] payload MCP:", json.loads(call["result"]["content"][0]["text"])["count"], "ativo(s)")

    reports = check(session.get(f"{API}/powerbi/reports/"), "listar relatórios").json()
    print(f"[ok] relatórios autorizados: {reports['count']} (embed real exige Power BI configurado)")

    print("\nSmoke test concluído com sucesso.")


if __name__ == "__main__":
    try:
        main()
    except requests.RequestException as exc:
        raise SystemExit(f"[FALHOU] erro de rede: {exc}") from exc
