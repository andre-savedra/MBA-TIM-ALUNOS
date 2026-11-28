#!/usr/bin/env bash
# Processo dedicado à ingestão MQTT (opcional).
#
# Use quando o backend rodar com mais de um worker: o supervisor embutido deve
# estar desligado (MQTT_EMBEDDED_SUPERVISOR=False) e apenas este processo mantém
# a conexão, evitando mensagens duplicadas.
set -euo pipefail

cd "$(dirname "$0")/../backend"

exec python manage.py ingest_mqtt
