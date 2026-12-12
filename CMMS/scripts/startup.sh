#!/usr/bin/env bash
# Startup do CMMS-SENAI no Azure Web App (ou localmente em modo produção).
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

cd "$ROOT/backend"
"$PYTHON_BIN" manage.py migrate --noinput
"$PYTHON_BIN" manage.py collectstatic --noinput

# O worker MQTT é iniciado pelo processo ASGI (apps.telemetry.apps).
# Em produção use uma única instância/worker (ver README).

# No App Service o WEBSITES_PORT é a porta que a plataforma espera.
APP_PORT="${WEBSITES_PORT:-${PORT:-8000}}"

exec "$PYTHON_BIN" -m uvicorn config.asgi:application \
  --host 0.0.0.0 \
  --port "$APP_PORT" \
  --workers "${UVICORN_WORKERS:-1}" \
  --proxy-headers \
  --forwarded-allow-ips="*"
