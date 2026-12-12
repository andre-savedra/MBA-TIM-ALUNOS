# Proposal

## Why

A primeira versão configurava o broker MQTT apenas por variáveis de ambiente e a
ingestão dependia de um comando externo. A planta precisa cadastrar o broker
pela interface, associar tópicos aos ativos e acompanhar os sinais em tempo real
sem manter o navegador aberto. As credenciais do broker também precisam ser
gerenciadas com segurança pelo ADMIN.

## What Changes

- Configuração do broker MQTT pela tela ADMIN: URL WebSocket (`ws://`/`wss://`)
  ou TCP (`mqtt://`/`mqtts://`), usuário, senha, client id, keepalive, QoS,
  tópicos extras e validação TLS.
- Senha criptografada no banco e nunca devolvida pela API.
- Worker persistente no backend que conecta/reconecta, assina os tópicos dos
  ativos, grava as mensagens e mantém status de conexão.
- Tela de configuração MQTT por ativo no inventário.
- Nova seção de Monitoramento com status do broker, ativos, últimos sinais,
  gráfico multivariável, lacunas preservadas e JSON original.
- Teste de conexão e endpoint de status para o frontend.

## Capabilities

### New Capabilities

- `mqtt-broker-management`: configuração administrativa do broker, worker
  persistente, associação de tópicos por ativo e monitoramento de sinais.

### Modified Capabilities

- `production-data`: a origem dos dados passa a ser configurável pela interface,
  mantendo o armazenamento bruto em JSON.

## Impact

- **Código**: `backend/apps/telemetry` (modelo, worker, criptografia), API de
  integrações, views de inventário/monitoramento e administração no frontend.
- **Banco**: nova tabela `MqttBrokerConfig` e migração aditiva.
- **Dependências**: `cryptography`; `paho-mqtt` já existente com transporte
  WebSocket.
- **Operação**: worker em uma única instância/processo; credenciais e tópicos
  administrados pelo ADMIN.
