# Spec Delta

## Purpose

Permite que o ADMIN configure o broker MQTT pela interface, associe tópicos aos
ativos e acompanhe os sinais em tempo real, com conexão persistente mantida pelo
backend e credenciais protegidas.

## ADDED Requirements

### Requirement: Configuração do broker pelo ADMIN

O sistema SHALL permitir que o perfil `admin` configure URL, usuário, senha,
client id, keepalive, QoS, tópicos extras e validação TLS do broker MQTT.

#### Scenario: Salvar configuração WebSocket
- **WHEN** o admin informa `ws://host:80/mqtt`, usuário e senha e salva
- **THEN** o backend aplica a configuração e passa a gerenciar a conexão

#### Scenario: Senha nunca recuperável
- **WHEN** qualquer cliente consulta a configuração ou o status do broker
- **THEN** a resposta contém apenas indicadores de senha configurada, nunca a senha ou o valor cifrado

#### Scenario: URL inválida
- **WHEN** o admin tenta habilitar o broker com URL vazia ou esquema não suportado
- **THEN** o sistema rejeita com mensagem clara

### Requirement: Conexão persistente independente do frontend

O sistema SHALL manter a conexão com o broker no backend, assinar os tópicos
configurados, reconectar automaticamente e persistir as mensagens recebidas.

#### Scenario: Receber e gravar mensagem
- **WHEN** uma mensagem chega a um tópico assinado
- **THEN** o payload bruto e o JSON são gravados e ficam disponíveis na API

#### Scenario: Frontend fechado
- **WHEN** o navegador é fechado
- **THEN** o worker continua conectado e gravando mensagens

#### Scenario: Queda do broker
- **WHEN** a conexão cai
- **THEN** o worker reconecta com espera progressiva e atualiza o status

### Requirement: Tópico MQTT por ativo

O sistema SHALL permitir configurar o tópico MQTT de cada ativo no inventário e
SHALL assinar automaticamente os tópicos das fontes ativas.

#### Scenario: Associar tópico
- **WHEN** o usuário autorizado informa o tópico de um ativo
- **THEN** o worker passa a assinar o tópico e as mensagens aparecem no monitoramento

#### Scenario: Fonte inativa
- **WHEN** a fonte de um ativo é desativada
- **THEN** o tópico deixa de ser assinado e o ativo sai das listas operacionais

### Requirement: Monitoramento de sinais

O sistema SHALL exibir status do broker, ativos com MQTT, últimos valores,
gráfico das variáveis numéricas e o JSON original.

#### Scenario: Gráfico com lacunas
- **WHEN** parte dos registros não contém a variável selecionada
- **THEN** o gráfico mantém lacunas sem interpolar valores

#### Scenario: Sem comunicação
- **WHEN** o ativo não envia dados dentro do limite configurado
- **THEN** a tela indica ausência de dados recentes e mantém o último valor conhecido

#### Scenario: Broker desabilitado
- **WHEN** o broker está desabilitado
- **THEN** a tela informa a indisponibilidade e o caminho para configuração, sem quebrar

### Requirement: Segurança das credenciais

O sistema SHALL restringir a configuração do broker ao ADMIN e MUST NOT
registrar ou devolver credenciais em logs, respostas ou auditoria.

#### Scenario: Acesso de perfil comum
- **WHEN** um perfil sem permissão administrativa tenta alterar o broker
- **THEN** o backend responde 403 e a configuração permanece inalterada
