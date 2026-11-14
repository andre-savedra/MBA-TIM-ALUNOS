# Spec Delta

## Purpose

Registra e conduz o trabalho de manutenção: da solicitação aberta por quem opera o equipamento até o encerramento da ordem, com responsável, prazo, prioridade e histórico auditável.

## ADDED Requirements

### Requirement: Abertura de solicitação de manutenção
O sistema SHALL permitir que usuários autenticados abram solicitações de manutenção descrevendo o problema, o ativo afetado e a urgência percebida.

#### Scenario: Operador abre solicitação
- **WHEN** um `operador` registra uma solicitação com ativo, descrição e prioridade
- **THEN** a solicitação é criada com número sequencial e situação inicial "solicitada"

#### Scenario: Solicitação sem ativo
- **WHEN** um usuário tenta registrar uma solicitação sem informar o ativo
- **THEN** o sistema rejeita o registro indicando o campo obrigatório

#### Scenario: Ativo inexistente ou arquivado
- **WHEN** a solicitação referencia um ativo inexistente ou arquivado
- **THEN** o sistema rejeita o registro

### Requirement: Ciclo de vida da ordem de manutenção
O sistema SHALL conduzir a ordem pelos estados "solicitada", "aberta", "em execucao", "encerrada" e "cancelada", permitindo apenas as transições definidas e MUST registrar autor, data e hora de cada transição.

#### Scenario: Aprovar solicitação em ordem
- **WHEN** um `analista_manutencao` ou `admin` aprova uma solicitação
- **THEN** a ordem passa a "aberta", com prazo e prioridade definidos, e a transição fica registrada no histórico

#### Scenario: Transição inválida
- **WHEN** alguém tenta alterar uma ordem de "encerrada" diretamente para "em execucao"
- **THEN** o sistema rejeita a alteração mantendo a situação atual

#### Scenario: Cancelar ordem
- **WHEN** um `analista_manutencao` ou `admin` cancela uma ordem não encerrada
- **THEN** a ordem passa a "cancelada" exigindo justificativa registrada no histórico

#### Scenario: Reabrir ordem encerrada
- **WHEN** um `analista_manutencao` ou `admin` reabre uma ordem encerrada
- **THEN** a ordem volta a "aberta", o prazo é redefinido e a reabertura fica registrada

### Requirement: Atribuição de responsável
O sistema SHALL permitir que apenas `analista_manutencao` e `admin` atribuam ordens a usuários de manutenção, e MUST permitir que o perfil `manutencao` apenas assuma ordens para si, sem atribuir a terceiros.

#### Scenario: Analista define responsável
- **WHEN** um `analista_manutencao` atribui uma ordem aberta a um usuário de manutenção
- **THEN** a ordem exibe o responsável e o usuário atribuído passa a vê-la na sua fila de trabalho

#### Scenario: Manutenção tenta atribuir a terceiro
- **WHEN** um usuário `manutencao` tenta atribuir uma ordem a outro usuário
- **THEN** o sistema responde 403 e a atribuição não é alterada

#### Scenario: Manutenção assume ordem para si
- **WHEN** um usuário `manutencao` assume uma ordem aberta sem responsável
- **THEN** ele se torna o responsável e a mudança é registrada no histórico

#### Scenario: Responsável inativo
- **WHEN** um usuário com ordens ativas é desativado
- **THEN** suas ordens abertas permanecem listadas como "sem responsável ativo" para reatribuição

### Requirement: Andamento e encerramento da ordem
O sistema SHALL permitir que o responsável registre o início da execução e que o encerramento informe o serviço executado, as horas trabalhadas e os materiais utilizados.

#### Scenario: Iniciar execução
- **WHEN** o responsável inicia a execução de uma ordem aberta
- **THEN** a ordem passa a "em execucao" e a data de início é registrada

#### Scenario: Encerrar com apontamento
- **WHEN** um `analista_manutencao`, `admin` ou o responsável encerra a ordem informando serviço executado e horas trabalhadas
- **THEN** a ordem passa a "encerrada" com data de encerramento e o apontamento fica disponível para consulta

#### Scenario: Encerrar sem serviço executado
- **WHEN** alguém tenta encerrar uma ordem sem descrever o serviço executado
- **THEN** o sistema rejeita o encerramento indicando o campo obrigatório

### Requirement: Prazo e sinalização de vencimento
O sistema SHALL registrar prazo de conclusão por ordem e SHALL classificar como "vencendo" as ordens abertas cujo prazo termina em até cinco dias corridos, e como "atrasada" as que já passaram do prazo.

#### Scenario: Ordem dentro do prazo
- **WHEN** uma ordem aberta tem prazo para daqui a dez dias
- **THEN** ela é exibida sem sinalização de vencimento

#### Scenario: Ordem vencendo em até cinco dias
- **WHEN** uma ordem aberta tem prazo para daqui a quatro dias
- **THEN** ela é sinalizada visualmente como vencendo, inclusive em listas e dashboards

#### Scenario: Ordem atrasada
- **WHEN** uma ordem aberta tem prazo anterior à data atual
- **THEN** ela é sinalizada como atrasada e permanece na lista de ordens em aberto

#### Scenario: Ordem encerrada fora do prazo
- **WHEN** uma ordem é encerrada após o prazo
- **THEN** o sistema registra o encerramento como fora do prazo para fins de indicador

### Requirement: Histórico e auditoria da ordem
O sistema SHALL manter histórico imutável de alterações de situação, responsável, prazo e prioridade de cada ordem, com autor e data.

#### Scenario: Consultar histórico
- **WHEN** o usuário abre o detalhe de uma ordem
- **THEN** ele vê a linha do tempo de transições e alterações com autor e data

#### Scenario: Tentativa de apagar histórico
- **WHEN** qualquer usuário tenta remover ou editar um registro de histórico
- **THEN** o sistema impede a operação

#### Scenario: Ordem sem histórico de criação
- **WHEN** uma ordem é criada
- **THEN** o evento de criação é registrado no histórico com o usuário que a abriu
