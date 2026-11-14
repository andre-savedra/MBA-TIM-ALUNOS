# Spec Delta

## Purpose

Modela a estrutura física da fábrica — unidades fabris, departamentos, linhas de produção e ativos aninhados — como base de organização para ordens de manutenção e dados de produção.

## ADDED Requirements

### Requirement: Cadastro da hierarquia fabril
O sistema SHALL permitir cadastrar, editar e consultar unidades fabris, departamentos e linhas de produção, com cada departamento pertencendo a uma unidade fabril e cada linha pertencendo a um departamento.

#### Scenario: Cadastrar unidade fabril
- **WHEN** um usuário autorizado cria uma unidade fabril com nome e código únicos
- **THEN** a unidade aparece na árvore de inventário e fica disponível para filtros

#### Scenario: Cadastrar departamento em unidade inexistente
- **WHEN** um usuário tenta criar um departamento vinculado a uma unidade fabril inexistente
- **THEN** o sistema rejeita a operação com erro de referência inválida

#### Scenario: Código duplicado
- **WHEN** um usuário tenta cadastrar uma unidade, departamento ou linha com código já existente no mesmo nível hierárquico
- **THEN** o sistema rejeita o cadastro e informa o conflito

#### Scenario: Visualizar árvore de inventário
- **WHEN** o usuário abre a seção de inventário
- **THEN** ele navega da unidade fabril até o ativo em níveis expansíveis, com busca por nome ou código

### Requirement: Ativos com até cinco níveis de aninhamento
O sistema SHALL permitir cadastrar ativos de qualquer linha de produção e aninhar subativos até cinco níveis de profundidade, MUST rejeitar tentativa de criar um sexto nível e MUST impedir ciclos na hierarquia.

#### Scenario: Criar subativo dentro do limite
- **WHEN** um usuário cria um subativo no quinto nível de um ativo
- **THEN** o subativo é criado e exibido na árvore sob seu ativo pai

#### Scenario: Exceder o limite de níveis
- **WHEN** um usuário tenta criar um ativo abaixo do quinto nível
- **THEN** o sistema rejeita a criação informando que o limite de cinco níveis foi atingido

#### Scenario: Movimentação que gera ciclo
- **WHEN** um usuário tenta mover um ativo para dentro de um de seus próprios descendentes
- **THEN** o sistema rejeita a movimentação

#### Scenario: Movimentação que excede o limite
- **WHEN** um usuário tenta mover um ativo com subativos para uma posição em que a subárvore ultrapassaria cinco níveis
- **THEN** o sistema rejeita a movimentação e mantém a estrutura anterior

### Requirement: Identificação do ativo
O sistema SHALL registrar para cada ativo um código de patrimônio único por unidade fabril, nome, tipo, situação de operação e a linha de produção à qual pertence.

#### Scenario: Código de patrimônio repetido
- **WHEN** um usuário cadastra um ativo com código de patrimônio já usado na mesma unidade fabril
- **THEN** o sistema rejeita o cadastro

#### Scenario: Situação do ativo
- **WHEN** o usuário altera a situação de um ativo para parado ou em manutenção
- **THEN** a nova situação é exibida na árvore de inventário e nas telas que listam esse ativo

### Requirement: Ordens de manutenção por nó do inventário
O sistema SHALL exibir as ordens de manutenção vinculadas a qualquer nó do inventário e MUST agregar, ao selecionar um nó pai, as ordens dos seus descendentes.

#### Scenario: Ordens do ativo
- **WHEN** o usuário seleciona um ativo na árvore
- **THEN** a tela lista as ordens diretamente vinculadas a ele, com número, situação, prazo e responsável

#### Scenario: Ordens agregadas da unidade fabril
- **WHEN** o usuário seleciona uma unidade fabril
- **THEN** a tela lista as ordens de todos os departamentos, linhas e ativos daquela unidade, informando a origem de cada ordem

#### Scenario: Nó sem ordens
- **WHEN** o usuário seleciona um nó sem ordens vinculadas
- **THEN** a tela exibe estado vazio explicativo, sem erro

### Requirement: Integridade na exclusão de nós
O sistema SHALL impedir a exclusão de nós do inventário que possuam filhos ou ordens de manutenção vinculadas, oferecendo arquivamento ou inativação como alternativa.

#### Scenario: Excluir nó com descendentes
- **WHEN** um usuário tenta excluir uma linha que possui ativos
- **THEN** o sistema rejeita a exclusão informando os vínculos existentes

#### Scenario: Arquivar nó
- **WHEN** um usuário arquiva um ativo sem pendências
- **THEN** o ativo deixa de aparecer nas listas operacionais, mas seu histórico permanece consultável

### Requirement: Busca de ativos e linhas para seleção
O sistema SHALL oferecer busca por nome ou código em ativos e linhas de produção, retornando resultados parciais ordenados por relevância, para uso em seletores e filtros.

#### Scenario: Busca por trecho do nome
- **WHEN** o usuário digita três ou mais caracteres do nome de um ativo
- **THEN** o sistema retorna os ativos correspondentes com o caminho hierárquico completo de cada um

#### Scenario: Busca sem resultados
- **WHEN** a busca não encontra ativos ou linhas correspondentes
- **THEN** o sistema retorna lista vazia sem erro e a interface informa que não há correspondências

#### Scenario: Busca ignora ativos arquivados
- **WHEN** o usuário busca um ativo que foi arquivado
- **THEN** os resultados não incluem ativos arquivados, mas o histórico do ativo continua acessível pelo inventário
