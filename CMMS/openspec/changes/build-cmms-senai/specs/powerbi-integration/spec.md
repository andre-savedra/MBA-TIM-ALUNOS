# Spec Delta

## Purpose

Leva relatórios gerenciais já existentes no Power BI para dentro do CMMS-SENAI, sem duplicar a lógica de BI e sem exigir que o usuário tenha conta no Power BI.

## ADDED Requirements

### Requirement: Configuração dos relatórios pelo ADMIN
O sistema SHALL permitir que o perfil `admin` cadastre relatórios do Power BI com nome, identificador do relatório, workspace e permissões de acesso por perfil de usuário.

#### Scenario: Cadastrar relatório
- **WHEN** o admin cadastra um relatório com nome, workspace e identificador válidos
- **THEN** o relatório fica disponível na seção de relatórios para os perfis autorizados

#### Scenario: Relatório sem identificador
- **WHEN** o admin tenta salvar um relatório sem o identificador do Power BI
- **THEN** o sistema rejeita o cadastro indicando o campo obrigatório

#### Scenario: Editar permissões do relatório
- **WHEN** o admin restringe um relatório ao perfil `analista_manutencao`
- **THEN** os demais perfis deixam de vê-lo no menu e a API nega acesso a eles

### Requirement: Autenticação server-side com o Power BI
O sistema SHALL obter as credenciais e os tokens de incorporação no backend, a partir de variáveis de ambiente ou cofre, e MUST NOT enviar segredos do Power BI para o navegador.

#### Scenario: Token gerado no backend
- **WHEN** um usuário autorizado abre um relatório
- **THEN** o backend obtém o token de incorporação e entrega ao frontend apenas o necessário para renderizar o relatório

#### Scenario: Credenciais ausentes
- **WHEN** as credenciais do Power BI não estão configuradas
- **THEN** a seção de relatórios informa indisponibilidade de configuração sem expor detalhes técnicos

#### Scenario: Inspeção do tráfego do navegador
- **WHEN** um usuário inspeciona as respostas da aplicação no navegador
- **THEN** nenhum segredo de cliente, senha ou token de serviço do Power BI está exposto

### Requirement: Visualização incorporada do relatório
O sistema SHALL exibir o relatório incorporado em uma tela da aplicação, respeitando o layout responsivo e permitindo abrir o relatório em nova aba como alternativa.

#### Scenario: Abrir relatório
- **WHEN** o usuário seleciona um relatório autorizado
- **THEN** o relatório é carregado dentro da aplicação, com filtros e páginas do próprio relatório disponíveis

#### Scenario: Acesso por celular
- **WHEN** o usuário abre o relatório em tela pequena
- **THEN** o relatório é exibido em área visível com possibilidade de tela cheia

#### Scenario: Relatório indisponível
- **WHEN** o Power BI retorna erro ao gerar o token de incorporação
- **THEN** a tela exibe mensagem de indisponibilidade e oferece o link direto do relatório, sem travar a aplicação

### Requirement: Controle de acesso aos relatórios
O sistema SHALL verificar no backend, a cada solicitação de incorporação, se o perfil do usuário tem permissão para aquele relatório.

#### Scenario: Perfil sem permissão
- **WHEN** um usuário sem permissão solicita a incorporação de um relatório
- **THEN** o backend responde 403 e nenhum token de incorporação é gerado

#### Scenario: Usuário não autenticado
- **WHEN** uma solicitação de incorporação chega sem autenticação válida
- **THEN** o backend responde 401

#### Scenario: Sessão expirada durante o uso
- **WHEN** o token de incorporação expira ou o usuário perde acesso
- **THEN** a aplicação solicita novo token ou informa a perda de acesso, sem expor dados do relatório
