# Spec Delta

## Purpose

Permite que sistemas terceiros acessem a API do CMMS-SENAI com credenciais próprias, revogáveis e com escopo limitado, sem reutilizar a senha de um usuário humano.

## ADDED Requirements

### Requirement: Emissão de chave de API pelo ADMIN
O sistema SHALL permitir que o perfil `admin` emita chaves de API, informando nome, usuário de serviço associado, escopos e data de expiração opcional.

#### Scenario: Emitir chave
- **WHEN** o admin cria uma chave com nome, escopos e expiração
- **THEN** o sistema exibe o valor da chave uma única vez e os metadados ficam listados na tela de administração

#### Scenario: Valor não recuperável
- **WHEN** o admin consulta a lista de chaves após a criação
- **THEN** apenas prefixo e últimos caracteres identificadores são exibidos, nunca o valor completo

#### Scenario: Escopo inválido
- **WHEN** o admin tenta criar uma chave com escopo não reconhecido
- **THEN** o sistema rejeita a criação e lista os escopos válidos

### Requirement: Armazenamento seguro da chave
O sistema SHALL armazenar apenas o hash da chave de API e MUST NOT persistir o valor em texto puro nem registrá-lo em logs.

#### Scenario: Chave não aparece em log
- **WHEN** uma requisição autenticada por chave de API é registrada em log
- **THEN** o registro mostra o identificador da chave, sem o valor secreto nem os dados sensíveis da requisição

#### Scenario: Banco comprometido
- **WHEN** o conteúdo da tabela de chaves é inspecionado
- **THEN** nenhum valor utilizável como credencial pode ser recuperado dele

### Requirement: Autenticação de sistemas terceiros por chave
O sistema SHALL aceitar chaves de API como forma de autenticação nas rotas de integração e MUST aplicar a essas chamadas os mesmos limites de escopo e de perfil do usuário de serviço associado.

#### Scenario: Chave válida com escopo suficiente
- **WHEN** um sistema terceiro envia uma chave válida com o escopo exigido pelo endpoint
- **THEN** a requisição é autorizada e os dados retornados respeitam as permissões do usuário de serviço

#### Scenario: Escopo insuficiente
- **WHEN** um sistema terceiro envia uma chave válida sem o escopo exigido
- **THEN** o sistema responde 403 indicando escopo insuficiente

#### Scenario: Chave inválida
- **WHEN** um sistema terceiro envia uma chave inexistente ou malformada
- **THEN** o sistema responde 401 sem revelar se a chave já existiu

### Requirement: Revogação e expiração imediatas
O sistema SHALL permitir revogar qualquer chave e MUST rejeitar imediatamente chaves revogadas ou expiradas, sem depender de reinício do serviço.

#### Scenario: Revogar chave
- **WHEN** o admin revoga uma chave ativa
- **THEN** a próxima requisição com essa chave é rejeitada com 401 e a chave aparece como revogada na listagem

#### Scenario: Chave expirada
- **WHEN** uma requisição usa uma chave cuja expiração já passou
- **THEN** a requisição é rejeitada com 401 e o motivo da expiração fica registrado

#### Scenario: Chave revogada não pode ser reativada
- **WHEN** o admin tenta reativar uma chave revogada
- **THEN** o sistema exige a criação de uma nova chave

### Requirement: Rastreabilidade de uso das chaves
O sistema SHALL registrar, para cada chave, a data do último uso e MUST manter registro de auditoria das operações de criação, revogação e alteração de escopo.

#### Scenario: Último uso atualizado
- **WHEN** uma chave autentica com sucesso uma requisição
- **THEN** a data do último uso da chave é atualizada na listagem de administração

#### Scenario: Auditoria de revogação
- **WHEN** uma chave é revogada
- **THEN** o registro de auditoria identifica quem revogou, quando e qual chave foi afetada
