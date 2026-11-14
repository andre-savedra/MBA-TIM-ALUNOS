# Spec Delta

## Purpose

Permite que assistentes de IA acessem o CMMS-SENAI por um servidor MCP controlado pelo ADMIN, com identidade própria, permissões explícitas e rastro de todas as operações realizadas.

## ADDED Requirements

### Requirement: Habilitação do servidor MCP pelo ADMIN
O sistema SHALL permitir que o perfil `admin` habilite e desabilite a exposição do servidor MCP do backend, e enquanto desabilitado o endpoint MCP MUST recusar todas as chamadas.

#### Scenario: Habilitar servidor MCP
- **WHEN** o admin habilita o servidor MCP
- **THEN** o endpoint MCP passa a aceitar conexões autenticadas com usuário de serviço autorizado

#### Scenario: Desabilitar servidor MCP
- **WHEN** o admin desabilita o servidor MCP
- **THEN** novas chamadas ao endpoint são recusadas imediatamente, sem reinício do serviço

#### Scenario: Tentar habilitar sem usuário de serviço
- **WHEN** o admin tenta habilitar o servidor MCP sem usuário de serviço configurado
- **THEN** o sistema bloqueia a habilitação indicando a pendência

#### Scenario: Acesso sem autenticação
- **WHEN** um cliente MCP chama o endpoint sem credencial válida
- **THEN** a chamada é rejeitada com 401

### Requirement: Usuário de serviço dedicado para IA
O sistema SHALL usar um usuário de serviço próprio, com perfil definido pelo ADMIN, como identidade de todas as operações realizadas via MCP, e MUST NOT reutilizar a identidade de um usuário humano em seu nome.

#### Scenario: Criar usuário de serviço
- **WHEN** o admin cria o usuário de serviço de IA com perfil `analista_manutencao`
- **THEN** as operações via MCP ficam registradas em nome desse usuário e limitadas às permissões do perfil

#### Scenario: Credencial do usuário de serviço rotacionada
- **WHEN** o admin rotaciona a credencial do usuário de serviço
- **THEN** a credencial anterior deixa de funcionar e a nova deve ser usada pelos clientes MCP

#### Scenario: Usuário de serviço desativado
- **WHEN** o admin desativa o usuário de serviço
- **THEN** todas as chamadas MCP são recusadas, independentemente do estado da chave usada

### Requirement: Ferramentas MCP de consulta
O sistema SHALL expor ferramentas MCP de consulta para inventário, ordens de manutenção e indicadores, retornando somente os dados permitidos ao perfil do usuário de serviço.

#### Scenario: Consultar ordens abertas
- **WHEN** um cliente MCP chama a ferramenta de listagem de ordens abertas com filtro de unidade fabril
- **THEN** ele recebe as ordens correspondentes com número, ativo, situação, prazo e responsável

#### Scenario: Consultar inventário
- **WHEN** um cliente MCP chama a ferramenta de busca de ativos por nome
- **THEN** ele recebe os ativos com hierarquia e situação

#### Scenario: Consulta além do escopo do perfil
- **WHEN** o usuário de serviço tem perfil sem acesso a uma área e o cliente MCP tenta consultá-la
- **THEN** a chamada retorna erro de permissão e nenhum dado é devolvido

### Requirement: Ferramentas MCP de escrita
O sistema SHALL permitir que o ADMIN decida se as ferramentas de escrita via MCP ficam ativas, e as escritas permitidas MUST passar pelas mesmas regras de negócio e validações da interface web.

#### Scenario: Criar solicitação via MCP
- **WHEN** as ferramentas de escrita estão ativas e o cliente MCP cria uma solicitação de manutenção com dados válidos
- **THEN** a solicitação é criada com número sequencial e registrada no histórico como originada do usuário de serviço

#### Scenario: Escrita bloqueada
- **WHEN** as ferramentas de escrita estão desativadas e o cliente MCP tenta criar uma ordem
- **THEN** a chamada é recusada e nada é gravado

#### Scenario: Dados inválidos via MCP
- **WHEN** o cliente MCP tenta criar uma solicitação sem ativo ou com ativo inexistente
- **THEN** a chamada retorna erro de validação equivalente ao da interface web

### Requirement: Auditoria das chamadas MCP
O sistema SHALL registrar cada chamada MCP com ferramenta invocada, parâmetros, usuário de serviço, resultado e data e hora, e MUST NOT registrar credenciais nos registros.

#### Scenario: Registrar chamada
- **WHEN** um cliente MCP executa qualquer ferramenta
- **THEN** um registro de auditoria é gravado com ferramenta, resultado e data e hora

#### Scenario: Credencial não registrada
- **WHEN** o registro de auditoria de uma chamada é consultado
- **THEN** o token ou chave utilizados não aparecem no conteúdo registrado

#### Scenario: Consultar auditoria
- **WHEN** o admin consulta o histórico de uso do MCP
- **THEN** ele vê as chamadas ordenadas por data, com filtro por ferramenta e por resultado
