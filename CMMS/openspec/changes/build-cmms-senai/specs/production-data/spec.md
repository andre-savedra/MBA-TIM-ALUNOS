# Spec Delta

## Purpose

Traz para dentro do CMMS a telemetria dos ativos conectados via IIoT, preservando os payloads originais em JSON e permitindo acompanhar o estado em tempo real e o histórico por variável.

## ADDED Requirements

### Requirement: Ativos conectados à integração industrial
O sistema SHALL permitir identificar quais ativos possuem integração IIoT ativa, registrando a origem dos dados e o conjunto de variáveis esperadas de cada ativo.

#### Scenario: Marcar ativo como conectado
- **WHEN** um usuário autorizado registra a conexão IIoT de um ativo com tópico e variáveis
- **THEN** o ativo passa a aparecer na seção de dados de produção como conectado

#### Scenario: Ativo sem conexão
- **WHEN** o usuário consulta a seção de dados de produção
- **THEN** apenas ativos com integração ativa são listados como conectados, e os demais aparecem em lista separada

#### Scenario: Última comunicação
- **WHEN** um ativo conectado deixa de enviar dados por período superior ao limite configurado
- **THEN** ele é sinalizado como sem comunicação recente, sem deixar de aparecer na lista

### Requirement: Ingestão de mensagens do broker MQTT
O sistema SHALL consumir mensagens de um broker MQTT configurado por variáveis de ambiente e SHALL armazenar cada mensagem recebida com o payload original, tópico, data e hora de recebimento e o ativo associado.

#### Scenario: Mensagem recebida com sucesso
- **WHEN** uma mensagem válida chega ao tópico assinado
- **THEN** o sistema persiste o payload original em JSON, o tópico, o horário de recebimento e o ativo correspondente

#### Scenario: Payload malformado
- **WHEN** uma mensagem chega com payload que não é JSON válido
- **THEN** o sistema registra a ocorrência como rejeitada, preserva o conteúdo bruto para diagnóstico e continua consumindo as próximas mensagens

#### Scenario: Tópico desconhecido
- **WHEN** uma mensagem chega em tópico sem ativo associado
- **THEN** o sistema armazena a mensagem como não vinculada, sem interromper a ingestão

#### Scenario: Broker indisponível
- **WHEN** o broker MQTT fica indisponível
- **THEN** o sistema tenta reconectar automaticamente com espera progressiva e registra a indisponibilidade sem derrubar a API

### Requirement: Preservação do payload não normalizado
O sistema SHALL armazenar e devolver os dados IIoT exatamente como recebidos, em JSON, e MUST NOT descartar campos desconhecidos nem alterar a estrutura original do payload.

#### Scenario: Campos extras preservados
- **WHEN** um payload contém campos não previstos no cadastro de variáveis
- **THEN** esses campos permanecem disponíveis na leitura do registro

#### Scenario: Leitura do payload original
- **WHEN** o usuário consulta os detalhes de uma mensagem
- **THEN** ele visualiza o JSON original formatado, sem perda de tipos ou valores

### Requirement: Visualização em tempo real
O sistema SHALL exibir, para o ativo conectado selecionado, os últimos valores recebidos, atualizando a tela periodicamente sem recarregar a página e indicando o horário do último dado.

#### Scenario: Acompanhar ativo conectado
- **WHEN** o usuário seleciona um ativo conectado e mantém a tela aberta
- **THEN** os últimos valores são atualizados automaticamente e o horário do último recebimento é exibido

#### Scenario: Sem dados recentes
- **WHEN** o ativo selecionado não envia dados durante a visualização
- **THEN** a tela indica ausência de dados recentes e mantém o último valor conhecido com seu horário

#### Scenario: Pausar atualização
- **WHEN** o usuário pausa a atualização automática
- **THEN** a tela deixa de buscar novos dados até que ele retome

### Requirement: Consulta de histórico com filtro de datas
O sistema SHALL permitir consultar o histórico de dados de um ativo por intervalo de datas, com paginação e indicação do total de registros.

#### Scenario: Consultar intervalo
- **WHEN** o usuário informa data inicial e final e consulta o histórico de um ativo
- **THEN** a tela lista as mensagens do intervalo em ordem decrescente de horário, com paginação

#### Scenario: Intervalo inválido
- **WHEN** a data inicial é posterior à data final
- **THEN** o sistema rejeita a consulta com mensagem clara

#### Scenario: Intervalo sem dados
- **WHEN** o intervalo consultado não possui registros
- **THEN** a tela informa que não há dados no período e mantém os filtros preenchidos

### Requirement: Gráficos de variáveis
O sistema SHALL gerar gráficos das variáveis numéricas identificadas no payload, no intervalo selecionado, permitindo escolher qual variável visualizar.

#### Scenario: Gráfico de uma variável
- **WHEN** o usuário escolhe uma variável numérica do ativo
- **THEN** o sistema exibe um gráfico da série temporal da variável no intervalo consultado

#### Scenario: Variável ausente em parte dos registros
- **WHEN** alguns registros do intervalo não contêm a variável escolhida
- **THEN** o gráfico mantém lacunas nos pontos sem valor, sem interpolar dados

#### Scenario: Variável não numérica
- **WHEN** o usuário seleciona uma variável cujo valor é textual
- **THEN** o sistema não gera gráfico e informa que a variável não é numérica
