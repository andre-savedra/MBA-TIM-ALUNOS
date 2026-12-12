# API do detector de anomalias

Base: `/api/v1/ml/`. Autenticação por JWT (interface) ou chave de API. As rotas de
treino/implanentação exigem a capacidade `telemetry.manage`; leitura exige
`telemetry.view`.

| Método | Rota | Permissão | Função |
| --- | --- | --- | --- |
| GET | `/ml/sources/{source}/dataset/?start&end` | ver telemetria | histórico convertido em leituras numéricas + variáveis |
| POST | `/ml/dataset/import/` (multipart `file` ou JSON no corpo) | ver telemetria | importa JSON sem gravar (até 25 MB) |
| GET/POST | `/ml/models/` | ver / gerenciar | lista modelos (filtro `?asset=`) / treina e salva |
| GET/DELETE | `/ml/models/{id}/` | ver / gerenciar | detalhe / exclusão |
| POST | `/ml/models/{id}/deploy/` | gerenciar | modo (`none`, `background`, `edge`), persistência, broker/tópico |
| POST | `/ml/models/{id}/edge-package/` | gerenciar | gera chave nova (`ml:edge`) e devolve o `.zip` |
| GET | `/ml/models/{id}/events/` | ver | episódios com a ordem vinculada |
| POST | `/ml/edge/heartbeat/` | chave `ml:edge` | status do app edge |
| POST | `/ml/edge/anomaly/` | chave `ml:edge` | episódio do edge → abre/anota ordem (409 fora do modo edge) |

## Dataset

```bash
curl "http://127.0.0.1:8000/api/v1/ml/sources/$SOURCE_ID/dataset/?start=2026-12-01&end=2026-12-12" \
  -H "Authorization: Bearer $ACCESS"
```

```json
{
  "source": {"id": "...", "topic": "cmms/uf1/at-1000"},
  "asset": {"id": "...", "name": "Compressor", "code": "AT-1000"},
  "readings": [{"t": "2026-12-12T09:31:30Z", "v": {"data[].data.velX": 1.77}}],
  "variables": [
    {"name": "data[].data.velX", "label": "velX", "group": "data[ ] › data", "numeric": true, "textual": false, "count": 10}
  ],
  "count": 1,
  "range": {"start": "...", "end": "..."}
}
```

Booleanos não entram em `readings`; a lista de variáveis marca `numeric`/`textual`.

## Treino

```bash
curl -X POST http://127.0.0.1:8000/api/v1/ml/models/ \
  -H "Authorization: Bearer $ACCESS" -H "Content-Type: application/json" \
  -d '{
    "name": "Detector compressor",
    "asset": "'$ASSET_ID'",
    "source": "'$SOURCE_ID'",
    "origin": "history",
    "variables": ["temperatura", "vibracao"],
    "failures_marked": ["2026-12-11T14:00:00Z"],
    "persistence": 3,
    "max_gap_minutes": 30
  }'
```

Também aceita `readings` (lista `{t, v}`) para origem `import`. Resposta inclui
`params`/`metrics` (limiar, falhas detectadas, falsos alarmes, avisos, variáveis
descartadas, período, ordens históricas e `scores` por leitura).

Erros: `400` para menos de 20 leituras normais, nenhuma variável utilizável ou
payload inválido; `403` para perfil sem `telemetry.manage`.

## Implantação

```bash
# background
curl -X POST .../ml/models/$ID/deploy/ -d '{"deployment":"background","persistence":3}'

# edge (broker local + tópico)
curl -X POST .../ml/models/$ID/deploy/ \
  -d '{"deployment":"edge","edge":{"broker_url":"127.0.0.1:1883","topic":"cmms/uf1/at-1000"}}'

# pacote (regera a chave a cada chamada)
curl -X POST .../ml/models/$ID/edge-package/ -d '{"system":"windows"}' -o cmms-edge.zip
```

O `.zip` contém `cmms-edge.exe` (Windows) ou `cmms-edge` (macOS, universal),
`config.json` (URL do CMMS, chave, modelo e broker) e `LEIA-ME.txt`. A chave
anterior é revogada a cada geração.

## Edge

`POST /ml/edge/heartbeat/`:

```json
{"connected": true, "broker_url": "127.0.0.1:1883",
 "topic": "cmms/uf1/at-1000", "messages": 120, "last_score": 0.42,
 "hostname": "PC-OFICINA", "status": "ok"}
```

`POST /ml/edge/anomaly/`:

```json
{"reading_at": "2026-12-12T09:31:30Z", "score": 9.4, "threshold": 1.2,
 "contributions": [{"variable": "temperatura", "z": 8.1, "value": 75.0}],
 "hostname": "PC-OFICINA", "consecutive": 3}
```

Resposta `201` com `event`, `order`, `order_created` (ou `200` com
`duplicate: true` no reenvio). Modelo fora do modo edge responde `409`; chave sem
o escopo `ml:edge` responde `403`.
