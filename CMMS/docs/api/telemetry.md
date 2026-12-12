# API de telemetria

Base: `http://127.0.0.1:8000/api/v1`. Leitura: `telemetry.view` / escopo
`telemetry:read`. Gestão de fontes: `telemetry.manage` / `telemetry:write`.

```bash
BASE=http://127.0.0.1:8000/api/v1
AUTH="Authorization: Bearer <access token>"
```

## Fontes conectadas

```bash
# Agrupado para a tela de dados de produção
curl -s "$BASE/telemetry/sources/?grouped=true" -H "$AUTH"

# Lista paginada simples
curl -s "$BASE/telemetry/sources/?page=1&page_size=20" -H "$AUTH"
```

Resposta agrupada:

```json
{
  "connected": [
    {
      "id": "…",
      "asset_name": "Compressor de Ar",
      "topic": "senai/linha-cnc/compressor",
      "connected": true,
      "last_message_at": "2026-11-28T10:00:00-03:00"
    }
  ],
  "disconnected": [],
  "assets_without_source": [],
  "counts": {"connected": 1, "disconnected": 0, "without_source": 0}
}
```

`connected` é calculado comparando o último recebimento com
`inactivity_limit_minutes` da fonte.

## Cadastrar fonte IIoT

```bash
curl -s -X POST "$BASE/telemetry/sources/" -H "$AUTH" \
  -H "Content-Type: application/json" \
  -d '{
    "asset": "<uuid-do-ativo>",
    "topic": "senai/linha-cnc/compressor",
    "expected_variables": ["pressao", "temperatura", "motor.rpm"],
    "inactivity_limit_minutes": 30,
    "description": "Gateway IIoT do compressor"
  }'
```

Tópicos aceitam curingas MQTT `+` e `#` (ex.: `senai/+/compressor`).

## Tempo real (polling)

```bash
# Últimas mensagens; use `since` para polling incremental
curl -s "$BASE/telemetry/sources/<uuid>/latest/?since=2026-11-28T09:59:00-03:00" -H "$AUTH"
```

Resposta inclui `latest_payload`, `last_received_at`, `connected` e
`has_recent_data`. Sem mensagens, `messages: []`, `latest_payload: null`.

## Histórico com filtro de datas

```bash
curl -s "$BASE/telemetry/sources/<uuid>/messages/?start=2026-11-01&end=2026-11-28&page=1&page_size=20" -H "$AUTH"
```

- `start`/`end` aceitam `AAAA-MM-DD` ou ISO 8601. Data final sem hora inclui o
  dia inteiro.
- `start > end` responde `400`.
- Período sem dados responde `200` com `count: 0`, `empty: true` e mensagem.
- Ordem decrescente de `received_at`.

Cada item preserva `payload` (JSON original), `raw_payload`, `topic`,
`received_at`, `status` (`accepted`/`rejected`/`unlinked`) e `error`.

## Variáveis e séries

```bash
# Variáveis detectadas no período (numéricas e textuais)
curl -s "$BASE/telemetry/sources/<uuid>/variables/?start=2026-11-01&end=2026-11-28" -H "$AUTH"

# Série de uma variável numérica
curl -s "$BASE/telemetry/sources/<uuid>/series/?variable=motor.rpm&start=2026-11-01&end=2026-11-28" -H "$AUTH"
```

Resposta da série:

```json
{
  "variable": "motor.rpm",
  "numeric": true,
  "points": [
    {"timestamp": "2026-11-28T09:55:00-03:00", "value": 1750},
    {"timestamp": "2026-11-28T10:00:00-03:00", "value": null},
    {"timestamp": "2026-11-28T10:05:00-03:00", "value": 1756}
  ],
  "gaps": 1
}
```

Lacunas são `null` (nunca interpoladas). Variável textual retorna
`numeric: false`, `points: []` e uma mensagem explicativa. Sem `variable`,
responde `400` listando as variáveis disponíveis.


## Configuração do broker MQTT (ADMIN)

```bash
# Ler configuração e status (a senha nunca é retornada)
curl -s "$BASE/integrations/mqtt/settings/" -H "$AUTH"

# Salvar URL WebSocket, usuário, senha e tópicos
curl -s -X PATCH "$BASE/integrations/mqtt/settings/" -H "$AUTH" \
  -H "Content-Type: application/json" \
  -d '{
    "enabled": true,
    "url": "ws://broker.exemplo:80/mqtt",
    "username": "usuario",
    "password": "<senha>",
    "client_id": "cmms-senai-web",
    "keepalive": 60,
    "qos": 0,
    "extra_topics": ["fabrica/+/status"]
  }'

# Solicitar reconexão/teste; acompanhe o status
curl -s -X POST "$BASE/integrations/mqtt/test/" -H "$AUTH"
curl -s "$BASE/integrations/mqtt/status/" -H "$AUTH"
```

- `settings` exige `admin.integrations`; `status` exige `telemetry.view`.
- A senha é criptografada no banco e nunca aparece em respostas/logs.
- A URL aceita `ws://`, `wss://`, `mqtt://` e `mqtts://`; o caminho padrão
  WebSocket é `/mqtt`.
- Habilitar sem URL retorna `400`. Tópicos podem ser cadastrados depois; o
  worker reconecta/assina assim que a fonte do ativo for criada.
- O worker do backend assina os tópicos e grava as mensagens; a tela de
  **Monitoramento** consome `latest`, `variables` e `series`.
