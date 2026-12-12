# Design

## Context

O CMMS já possui `TelemetrySource` por ativo e persistência de mensagens em
`TelemetryMessage`. Faltava uma configuração de broker administrável e um worker
que sobrevivesse ao fechamento do navegador.

## Decisions

### 1. Configuração única no banco

`MqttBrokerConfig` é um singleton (`id=1`) com URL, usuário, senha cifrada,
client id, keepalive, QoS, tópicos extras e campos de status. A API expõe
somente metadados; a senha é write-only.

### 2. Criptografia da senha

A senha é cifrada com Fernet. A chave é derivada de `MQTT_CREDENTIALS_KEY` ou,
na ausência dela, de `SECRET_KEY`. Trocar a chave exige salvar a senha
novamente. Logs e respostas nunca recebem o valor em claro.

### 3. Worker em thread no processo web

`MqttBrokerManager` roda em uma thread daemon iniciada no `AppConfig.ready()`
quando o processo é um servidor web (`runserver`, Uvicorn, Gunicorn etc.).
Ele lê a configuração do banco, conecta via `paho-mqtt` (`transport=websockets`
para `ws/wss`), assina os tópicos das fontes ativas e grava em lote. Mudanças de
configuração/tópicos são detectadas a cada 2 s e provocam reconexão/reassinatura.
Um comando `mqtt_worker` permite separar o processo e
`MQTT_WORKER_ENABLED=false` desliga o worker do processo web.

### 4. Tópico no ativo

O tópico continua em `TelemetrySource`, ligado 1:1 ao ativo. A UI do inventário
abre um diálogo para criar/editar a fonte; a UI de monitoramento permite editar a
fonte do ativo selecionado. Tópicos extras ficam na configuração do broker.

### 5. Monitoramento por polling

A tela consulta status, fontes, `latest`, `variables` e `series` a cada 5 s
(com pausa). O gráfico usa eixo temporal linear e preserva lacunas (`null`), sem
interpolar. O histórico completo continua disponível em Dados de Produção.

## Risks / Trade-offs

- Múltiplas instâncias do Web App duplicariam a assinatura; a operação deve usar
  uma instância/worker dedicado.
- ACLs do broker podem permitir conexão mas bloquear assinatura/publicação de um
  tópico; o status do worker e os tópicos assinados ajudam no diagnóstico.
- `ws://` transmite credenciais sem TLS; em produção prefira `wss://`.
