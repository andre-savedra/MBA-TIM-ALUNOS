# Telemetria IIoT e broker MQTT

## Visão geral

O backend assina tópicos MQTT, persiste o payload **exatamente como recebido**
(JSON + texto bruto) e expõe leitura em tempo real (polling) e histórica. Não há
normalização na escrita: campos extras e aninhamentos são preservados.

Fluxo:

```
broker MQTT (WebSocket/TCP)
        -> worker do backend (thread MqttBrokerManager)
        -> TelemetryMessage (JSONField + payload bruto)
        -> API /telemetry/sources/{id}/...
        -> Monitoramento / Dados de Produção
```

O worker é iniciado pelo processo web quando `MQTT_WORKER_ENABLED=true` e
reconecta sozinho; o frontend apenas configura e consulta.

## Configuração pela interface (recomendado)

Em **Administração > Broker MQTT** o ADMIN informa:

- URL do broker: `ws://`, `wss://`, `mqtt://` ou `mqtts://`
  (exemplo de WebSocket: `ws://broker.exemplo:80/mqtt`);
- usuário e senha;
- client id, keepalive e QoS;
- tópicos extras (além dos tópicos cadastrados nos ativos);
- validação de certificado TLS para `wss`/`mqtts`.

A senha é gravada **criptografada** no banco e nunca é devolvida pela API. A
conexão é mantida por uma thread do backend, que reconecta automaticamente,
assina os tópicos e grava as mensagens mesmo com o navegador fechado. O botão
**Testar conexão** solicita uma reconexão imediata e o status aparece na própria
tela e em **Monitoramento**.

No inventário, selecione um ativo e use o ícone de Wi-Fi para definir o tópico
MQTT daquele ativo. O tópico é assinado pelo worker e as mensagens passam a
aparecer em **Monitoramento**.

### Variáveis de ambiente

| Variável | Padrão | Descrição |
| --- | --- | --- |
| `MQTT_WORKER_ENABLED` | `true` | Inicia o worker no processo web |
| `MQTT_CREDENTIALS_KEY` | `SECRET_KEY` | Chave estável para criptografar a senha do broker |
| `MQTT_BROKER_HOST` / `MQTT_BROKER_PORT` | `localhost`/`1883` | Fallback do comando legado |
| `MQTT_USERNAME` / `MQTT_PASSWORD` | vazio | Fallback do comando legado |
| `MQTT_USE_TLS` | `false` | Fallback do comando legado |
| `MQTT_CLIENT_ID` | `cmms-senai-ingest` | Client id do comando legado |
| `MQTT_TOPICS` | `cmms/+/+` | Tópicos do comando legado |
| `MQTT_BATCH_SIZE` | `50` | Mensagens por lote |
| `TELEMETRY_INACTIVITY_MINUTES` | `30` | Limiar padrão de “sem comunicação” |

Trocar `MQTT_CREDENTIALS_KEY` (ou `SECRET_KEY`, quando não há chave dedicada)
invalida a senha criptografada: salve a senha novamente na tela do broker.

## Contrato de tópicos

Recomendado: `{planta}/{linha}/{ativo}`. Exemplos:

```
senai/linha-cnc/compressor
senai/linha-cnc/torno-01
```

Cadastre uma `TelemetrySource` por ativo/tópico na tela **Dados de Produção**
(ou via `POST /api/v1/telemetry/sources/`). Mensagens de tópico sem fonte são
gravadas como `unlinked`; JSON inválido é gravado como `rejected` com o texto
bruto — a ingestão continua.

Payload de exemplo:

```json
{
  "pressao": 6.8,
  "temperatura": 70.2,
  "motor": {"rpm": 1750},
  "gateway": {"rssi": -58, "firmware": "2.3.1"}
}
```

Variáveis de gráfico são extraídas na leitura por `flatten_payload`
(`motor.rpm`, `gateway.rssi` etc.), sem alterar o JSON armazenado.

## Worker e processo dedicado

Por padrão o worker sobe dentro do processo ASGI (Uvicorn), por causa do
`TelemetryConfig.ready()`. Use **uma única instância/worker**. Para separar o
worker do processo web:

```bash
# no processo web
MQTT_WORKER_ENABLED=false uvicorn config.asgi:application ...

# processo dedicado
python manage.py mqtt_worker
```

O comando legado `ingest_mqtt` continua disponível para conexões TCP
configuradas por variáveis de ambiente; ele não usa a configuração da interface.

## Executar a ingestão legada

Validação de configuração (não conecta):

```bash
cd backend
uv run python manage.py ingest_mqtt --self-test
```

Contra um broker local:

```bash
cd backend
uv run python manage.py ingest_mqtt \
  --broker localhost --port 1883 \
  --topic "senai/#"
```

Encerramento gracioso com `Ctrl+C`/SIGTERM grava o lote pendente. Reconexão usa
espera progressiva (1 s até 60 s) sem derrubar a API.

Broker de teste com Docker:

```bash
docker run --rm -p 1883:1883 eclipse-mosquitto:2 \
  mosquitto -c /mosquitto-no-auth.conf
```

Publique uma mensagem de teste (com `mosquitto_pub` instalado):

```bash
mosquitto_pub -h localhost -t senai/linha-cnc/compressor \
  -m '{"pressao": 6.9, "temperatura": 71, "motor": {"rpm": 1752}}'
```

## Produção (Azure Web App)

O worker inicia junto do processo ASGI quando `MQTT_WORKER_ENABLED=true`.
**Rode em uma única instância** (`WEBSITE_INSTANCE_COUNT=1`,
`UVICORN_WORKERS=1` ou WebJob dedicado): em escala horizontal cada instância
receberia as mesmas mensagens e geraria duplicidade. Para um worker separado,
desligue o do processo web e execute `manage.py mqtt_worker`.

## Operação e retenção

- Índices por `(source, received_at)` e `(topic, received_at)`.
- Histórico sempre paginado (máx. 200 por página); séries limitadas a 2.000
  pontos por consulta.
- Defina uma política de retenção/arquivamento conforme o volume da planta.
  Não há expurgo automático nesta versão.
- Monitore fontes `disconnected` na tela de dados de produção e os status
  `rejected`/`unlinked` para diagnosticar gateways.
