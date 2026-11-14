# Spec Delta

## Purpose

Define quem pode entrar no CMMS-SENAI e o que cada perfil pode fazer, garantindo autenticação por token e autorização coerente nas APIs e nas telas.

## ADDED Requirements

### Requirement: Autenticação por token JWT
O sistema SHALL autenticar usuários por e-mail e senha, emitindo um token de acesso de curta duração e um token de renovação, e MUST rejeitar requisições sem token válido.

#### Scenario: Login com credenciais válidas
- **WHEN** o usuário informa e-mail e senha corretos
- **THEN** o sistema devolve token de acesso, token de renovação e os dados do usuário com seu perfil

#### Scenario: Credenciais inválidas
- **WHEN** o usuário informa senha incorreta
- **THEN** o sistema responde com erro de credenciais inválidas sem revelar se o e-mail existe

#### Scenario: Requisição sem token
- **WHEN** uma API protegida é chamada sem cabeçalho de autorização
- **THEN** o sistema responde 401 e não retorna dados de negócio

#### Scenario: Token expirado
- **WHEN** uma requisição é feita com token de acesso expirado
- **THEN** o sistema responde 401 e o cliente pode renovar a sessão com o token de renovação

#### Scenario: Renovação de sessão
- **WHEN** o cliente envia um token de renovação válido
- **THEN** o sistema emite um novo token de acesso sem exigir nova senha

#### Scenario: Logout
- **WHEN** o usuário encerra a sessão
- **THEN** o token de renovação é invalidado e o cliente não consegue mais renovar o acesso

### Requirement: Quatro perfis de usuário
O sistema SHALL classificar cada usuário em exatamente um dos perfis `admin`, `manutencao`, `operador` ou `analista_manutencao`, e o perfil determina as permissões efetivas do usuário.

#### Scenario: Perfil admin
- **WHEN** um usuário com perfil `admin` acessa qualquer recurso do sistema
- **THEN** ele pode visualizar e modificar todos os recursos, incluindo administração de usuários, chaves de API e configurações

#### Scenario: Perfil manutencao
- **WHEN** um usuário com perfil `manutencao` acessa o sistema
- **THEN** ele visualiza as ordens de manutenção e avança o andamento das ordens abertas, mas não pode atribuir ordens a outros usuários nem acessar telas administrativas

#### Scenario: Perfil operador
- **WHEN** um usuário com perfil `operador` acessa o sistema
- **THEN** ele visualiza as ordens de manutenção e pode abrir novas solicitações, mas não pode alterar andamento, atribuir responsáveis nem encerrar ordens

#### Scenario: Perfil analista_manutencao
- **WHEN** um usuário com perfil `analista_manutencao` acessa o sistema
- **THEN** ele acessa dashboards gerenciais, define responsáveis pelas ordens, encerra ordens e abre ordens

#### Scenario: Perfil desconhecido
- **WHEN** um usuário sem perfil atribuído tenta acessar qualquer recurso
- **THEN** o sistema nega o acesso com 403 e registra a tentativa

### Requirement: Autorização aplicada no servidor
O sistema SHALL validar permissões no backend em cada requisição, independentemente do que a interface exibe, e MUST NOT confiar em restrições aplicadas apenas no frontend.

#### Scenario: Chamada direta à API sem permissão
- **WHEN** um usuário `operador` chama diretamente uma API restrita a análise
- **THEN** o sistema responde 403 sem executar a operação e sem retornar dados do recurso

#### Scenario: Interface coerente com permissões
- **WHEN** um usuário sem permissão de escrita abre uma tela de listagem
- **THEN** os controles de escrita não são oferecidos e a API correspondente também os rejeitaria

#### Scenario: Isolamento de dados por perfil
- **WHEN** um usuário sem permissão consulta recursos de administração
- **THEN** a resposta não contém dados de outros usuários, chaves de API ou configurações sensíveis

### Requirement: Administração de usuários
O sistema SHALL permitir que o perfil `admin` crie, edite, desative e redefina senha de usuários, atribuindo a cada um um perfil.

#### Scenario: Criar usuário
- **WHEN** o admin cadastra um usuário com nome, e-mail, perfil e senha inicial
- **THEN** o usuário é criado e consegue autenticar com as credenciais definidas

#### Scenario: E-mail duplicado
- **WHEN** o admin tenta criar um usuário com e-mail já cadastrado
- **THEN** o sistema rejeita a criação informando que o e-mail já está em uso

#### Scenario: Desativar usuário
- **WHEN** o admin desativa um usuário existente
- **THEN** o acesso desse usuário é negado de imediato, mesmo com token de renovação em mãos, e o histórico dele permanece no sistema

### Requirement: Proteção de credenciais armazenadas
O sistema SHALL armazenar senhas apenas como hash resistente a força bruta e MUST NOT retornar senhas, hashes ou tokens de outros usuários em nenhuma resposta de API.

#### Scenario: Senha nunca exposta
- **WHEN** qualquer cliente consulta a lista de usuários
- **THEN** a resposta contém identificador, nome, e-mail, perfil e situação, sem senha, hash ou token

#### Scenario: Política de senha
- **WHEN** um usuário define uma senha fraca durante o cadastro ou redefinição
- **THEN** o sistema rejeita a senha com a regra mínima não atendida
