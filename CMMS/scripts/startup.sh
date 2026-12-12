#!/usr/bin/env bash
# Startup do CMMS-SENAI no Azure App Service (ou localmente em modo produção).
# Um único processo serve a API (/api), o MCP (/mcp) e o frontend compilado.
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"

if [ -f "$ROOT/backend/uv.lock" ] && [ -x "$ROOT/backend/.venv/bin/python" ]; then
  PYTHON_BIN="${PYTHON_BIN:-$ROOT/backend/.venv/bin/python}"
elif [ -x "$ROOT/antenv/bin/python" ]; then
  PYTHON_BIN="${PYTHON_BIN:-$ROOT/antenv/bin/python}"
else
  PYTHON_BIN="${PYTHON_BIN:-python}"
fi

export DJANGO_SETTINGS_MODULE="${DJANGO_SETTINGS_MODULE:-config.settings}"

# SQLite: garante a pasta do banco (ex.: sqlite:////home/data/cmms.sqlite3).
case "${DATABASE_URL:-}" in
  sqlite:////*) mkdir -p "$(dirname "/${DATABASE_URL#sqlite:////}")" ;;
esac

cd "$ROOT/backend"
"$PYTHON_BIN" manage.py migrate --noinput
"$PYTHON_BIN" manage.py collectstatic --noinput

# Primeiro acesso: cria o administrador definido nas App Settings, se ainda não existir.
if [ -n "${DJANGO_SUPERUSER_EMAIL:-}" ] && [ -n "${DJANGO_SUPERUSER_PASSWORD:-}" ]; then
  "$PYTHON_BIN" manage.py createsuperuser --noinput >/dev/null 2>&1 \
    && echo "Administrador ${DJANGO_SUPERUSER_EMAIL} criado." \
    || echo "Administrador ${DJANGO_SUPERUSER_EMAIL} já existe."
fi

# O worker MQTT é iniciado pelo processo ASGI (apps.telemetry.apps): use uma instância.
APP_PORT="${WEBSITES_PORT:-${PORT:-8000}}"

exec "$PYTHON_BIN" -m uvicorn config.asgi:application \
  --host 0.0.0.0 \
  --port "$APP_PORT" \
  --workers "${UVICORN_WORKERS:-1}" \
  --proxy-headers \
  --forwarded-allow-ips="*"
