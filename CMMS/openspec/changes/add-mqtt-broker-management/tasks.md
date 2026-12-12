# Tasks

## 1. Backend: configuração e credenciais

- [x] 1.1 Criar `MqttBrokerConfig` singleton com URL, usuário, senha cifrada, client id, keepalive, QoS, tópicos extras, validação TLS e status, com migração aditiva e testes de criptografia
- [x] 1.2 Implementar API ADMIN de leitura/atualização, teste de conexão e status somente leitura para perfis de telemetria, sem expor senha
- [x] 1.3 Implementar criptografia Fernet com chave derivada de `MQTT_CREDENTIALS_KEY`/`SECRET_KEY` e testes de persistência sem texto puro

## 2. Backend: worker MQTT persistente

- [x] 2.1 Implementar `MqttBrokerManager` com conexão WebSocket/TCP via paho, assinatura dos tópicos ativos, reconexão com backoff e status persistido
- [x] 2.2 Persistir mensagens recebidas em lote usando a ingestão existente, preservando JSON bruto e campos extras
- [x] 2.3 Iniciar o worker no processo web e criar o comando `mqtt_worker` para processo dedicado, documentando a limitação de uma instância
- [x] 2.4 Testar parsing de URL, tópicos, flush de mensagens, status e ausência de autostart em testes/comandos

## 3. Frontend: configuração e monitoramento

- [x] 3.1 Implementar tela ADMIN de broker MQTT com URL, credenciais write-only, tópicos, teste, status e indicador de worker
- [x] 3.2 Implementar diálogo MQTT por ativo no inventário e na tela de monitoramento
- [x] 3.3 Implementar seção Monitoramento com status do broker, ativos, últimos sinais, gráfico multivariável com lacunas, JSON e pausa
- [x] 3.4 Adicionar rotas/menus, testes Vitest e capturas responsivas em 375/768/1440 px

## 4. Operação e documentação

- [x] 4.1 Atualizar `.env.example`, startup, README e `docs/telemetry.md` para worker/configuração pela UI e chave de criptografia
- [x] 4.2 Documentar endpoints do broker em `docs/api/telemetry.md` e validar conexão WebSocket autenticada contra o broker de exemplo
- [x] 4.3 Executar suíte backend/frontend, lint, typecheck, verificação de segredos e smoke test local
