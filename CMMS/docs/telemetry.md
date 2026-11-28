# Integração IIoT (MQTT)

Os dados da planta chegam por um broker MQTT — TCP (`mqtt://`) ou **WebSocket**
(`ws://`/`wss://`) — e são gravados **sem normalização**: o payload original em JSON é
preservado e devolvido como recebido.

## Como funciona

1. O ADMIN configura a conexão em **Administração → MQTT / IIoT** (nada de variável de
   ambiente para o host).
2. O backend mantém a conexão ativa com um **supervisor** embutido: ao salvar, ele reconecta em
   até 2 segundos; se cair, tenta novamente com espera exponencial.
3. Todas as mensagens recebidas no filtro de tópicos são gravadas por **tópico** e vinculadas ao
   **ativo** cuja fonte (`TelemetrySource`) usa aquele tópico exato. Tópicos sem fonte são
   gravados como `unlinked`, para diagnóstico.
4. A tela do ativo (`/inventory/assets/<id>`) mostra o gráfico do período, permite trocar a
   variável e exportar os dados filtrados em JSON.

## Configuração (Administração → MQTT / IIoT)

| Campo | Descrição |
| --- | --- |
| Habilitar | Liga/desliga a conexão sem reiniciar o backend |
| URL do broker | `ws://20.25.177.183:80/mqtt`, `wss://…`, `mqtt://host:1883` ou `mqtts://…` |
| Usuário / Senha | Opcionais; a senha nunca é devolvida pela API |
| Filtro de tópicos | `cmms/#` (padrão `#` = todos) |
| QoS | 0, 1 ou 2 |

Exemplo de conexão WebSocket:

```
ws://20.25.177.183:80/mqtt
```

O caminho após o host (`/mqtt`) é usado como *path* do WebSocket; sem caminho, assume-se
`/mqtt`. O esquema define o transporte e o TLS: `ws`/`wss` → WebSocket; `mqtt`/`mqtts` → TCP.

A tela exibe a situação (`desabilitado`, `conectando`, `conectado`, `erro`), a última conexão,
a última mensagem e a mensagem do último erro.

## Contrato de tópicos

Cada fonte cadastrada tem um tópico **exato**; o supervisor assina o filtro configurado.
Convenção sugerida (usada pelo seed):

```
cmms/{unidade}/{departamento}/{linha}/{codigo-do-ativo}
cmms/uf1/usi/lm1/at-1000
```

Payload de exemplo (qualquer JSON é aceito; campos desconhecidos são preservados):

```json
{
  "temperatura": 62.4,
  "vibracao": 2.18,
  "pressao": 7.42,
  "estado": "ligado",
  "origem": {"gateway": "gw-01", "protocolo": "mqtt"}
}
```

Mensagem com JSON inválido é gravada como `rejected`, com o conteúdo bruto preservado em
`raw_payload`; a ingestão continua nas próximas mensagens.

## Supervisor embutido x processo dedicado

Por padrão o supervisor roda **dentro do processo do backend** (`MQTT_EMBEDDED_SUPERVISOR=True`),
o que funciona bem em desenvolvimento e em um Web App com **um** worker.

Se o deploy usar mais de um worker/instância, desligue o supervisor embutido e execute um
processo dedicado — assim apenas um consumidor mantém a conexão:

```bash
cd backend
uv run python manage.py ingest_mqtt
```

```env
MQTT_EMBEDDED_SUPERVISOR=False
```

O comando `ingest_mqtt` aplica a configuração salva no banco em tempo real (intervalo padrão de
2 s, ajustável com `--interval`) e também é o fallback para diagnóstico.

## Retenção

Não há expurgo automático nesta versão. Para volumes altos, agende a remoção de mensagens
antigas (`TelemetryMessage.objects.filter(received_at__lt=limite).delete()`) ou particione a
tabela; o índice `(source, received_at)` mantém as consultas por período rápidas.

## Diagnóstico

- **Tela de administração**: situação, último erro, última mensagem.
- **API**: `GET /api/v1/telemetry/sources/?communication=offline` lista fontes sem comunicação.
- **Logs**: o supervisor registra conexão, desconexão e falhas de conexão sem expor senhas.
