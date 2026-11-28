#!/usr/bin/env bash
# Startup do Azure Web App: migra o banco, coleta estáticos e sobe o ASGI.
set -euo pipefail

cd "$(dirname "$0")/.."

cd backend

# As migrações são aditivas: nunca remova colunas usadas pela versão anterior.
python manage.py migrate --noinput
python manage.py collectstatic --noinput

# O supervisor MQTT roda embutido no processo. Mantenha UM worker para não
# duplicar mensagens; com mais workers, defina MQTT_EMBEDDED_SUPERVISOR=False e
# rode scripts/ingest.sh em um processo dedicado.
exec gunicorn config.wsgi:application \
  --bind "0.0.0.0:${PORT:-8000}" \
  --workers "${GUNICORN_WORKERS:-1}" \
  --timeout 120 \
  --access-logfile -
