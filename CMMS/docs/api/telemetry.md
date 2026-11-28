# API de telemetria

Base: `/api/v1/telemetry/`. Escopo de chave de API: `telemetry:read`.

## Configuração da conexão MQTT

A conexão do broker é configurada em `GET/PATCH /api/v1/mqtt/settings/` (somente perfil
`admin`). Campos: `enabled`, `broker_url` (`ws://`, `wss://`, `mqtt://`, `mqtts://`),
`username`, `password` (apenas escrita), `topic_filter`, `qos`. A resposta traz
`connection_status`, `last_error`, `last_connected_at` e `last_message_at`.

## Endpoints

| Método | Rota | Descrição |
| --- | --- | --- |
| GET/POST | `/telemetry/sources/` | Fontes IIoT (`?communication=online|offline`, `?asset=`, `?search=`) |
| GET/PATCH | `/telemetry/sources/{id}/` | Detalhe/edição da fonte |
| GET | `/telemetry/sources/{id}/latest/` | Últimas mensagens e payload atual (`?since=`, `?limit=`) |
| GET | `/telemetry/sources/{id}/messages/` | Histórico (`?start=`, `?end=`, `?page=`) |
| GET | `/telemetry/sources/{id}/series/` | Série de uma variável (`?variable=`, `?start=`, `?end=`) |
| GET | `/telemetry/sources/{id}/export/` | Download JSON das mensagens do período |

Datas aceitam ISO 8601 (`2026-11-28T10:00:00-03:00`). `start` posterior a `end` retorna `400`.

## Exemplos

```bash
# Últimas mensagens (polling a cada 5 s)
curl "http://127.0.0.1:8000/api/v1/telemetry/sources/1/latest/" -H "Authorization: Bearer $ACCESS"

# Histórico do período
curl "http://127.0.0.1:8000/api/v1/telemetry/sources/1/messages/?start=2026-11-01T00:00:00-03:00&end=2026-11-28T23:59:59-03:00" \
  -H "Authorization: Bearer $ACCESS"

# Série de uma variável numérica
curl "http://127.0.0.1:8000/api/v1/telemetry/sources/1/series/?variable=temperatura" \
  -H "Authorization: Bearer $ACCESS"
```

Resposta de `series/`:

```json
{
  "variable": "temperatura",
  "start": "2026-11-27T10:00:00-03:00",
  "end": "2026-11-28T10:00:00-03:00",
  "numeric_variables": ["pressao", "temperatura", "vibracao"],
  "points": [
    {"timestamp": "2026-11-28T09:50:00-03:00", "value": 62.5},
    {"timestamp": "2026-11-28T09:55:00-03:00", "value": null},
    {"timestamp": "2026-11-28T10:00:00-03:00", "value": 63.2}
  ]
}
```

`value: null` representa mensagem sem a variável (lacuna preservada, sem interpolação).

## Mensagens

Cada item de `messages/` traz o payload **original**:

```json
{
  "id": 42,
  "topic": "cmms/uf1/usi/lm1/at-1000",
  "payload": {"temperatura": 63.2, "origem": {"gateway": "gw-01"}},
  "raw_payload": "{\"temperatura\": 63.2, ...}",
  "received_at": "2026-11-28T10:00:00-03:00",
  "status": "accepted",
  "error": "",
  "flat": {"temperatura": 63.2, "origem.gateway": "gw-01"}
}
```

`status`: `accepted` (fonte encontrada), `unlinked` (tópico sem fonte) ou `rejected` (payload
não é JSON válido; o conteúdo bruto é preservado em `raw_payload`).

## Exportação JSON

```
GET /api/v1/telemetry/sources/{id}/export/?start=…&end=…
```

Responde como anexo (`Content-Disposition: attachment`) com:

```json
{
  "exported_at": "2026-11-28T13:00:00-03:00",
  "source": {"id": 7, "asset": "AT-1000", "asset_name": "Compressor principal", "topic": "cmms/uf1/usi/lm1/at-1000"},
  "range": {"start": "2026-11-28T00:00:00-03:00", "end": "2026-11-28T13:00:00-03:00"},
  "count": 2,
  "total": 2,
  "truncated": false,
  "messages": [
    {"id": 1, "topic": "cmms/uf1/usi/lm1/at-1000", "received_at": "2026-11-28T10:00:00-03:00", "status": "accepted", "payload": {"temperatura": 63.2}}
  ]
}
```

O limite por arquivo é de 5 000 mensagens; quando houver mais, `truncated` vem `true` e
`total` informa o total real do período.
