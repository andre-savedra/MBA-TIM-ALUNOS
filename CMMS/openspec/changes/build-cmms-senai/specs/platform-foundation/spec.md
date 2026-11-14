# Spec Delta

## Purpose

Estabelece a base compartilhada do CMMS-SENAI: organização do repositório, configuração por ambiente, shell responsivo de navegação e infraestrutura de testes, para que todas as demais capabilities sejam construídas sobre o mesmo contrato de execução.

## ADDED Requirements

### Requirement: Repositório único com backend e frontend independentes
O sistema SHALL residir em um único repositório contendo backend e frontend como projetos separados, cada um com seus próprios comandos de instalação, execução e teste.

#### Scenario: Build independente das duas camadas
- **WHEN** um desenvolvedor executa os comandos de build do backend e do frontend a partir do repositório
- **THEN** cada camada é construída sem depender de artefatos gerados pela outra, e o frontend consome o backend apenas pela API HTTP

#### Scenario: Clonar e executar localmente
- **WHEN** o repositório é clonado em uma máquina limpa e as instruções do README são seguidas
- **THEN** backend e frontend sobem localmente e a aplicação abre no navegador com dados de um ambiente de desenvolvimento

### Requirement: Configuração por ambiente sem segredos no código
O sistema SHALL ler toda configuração sensível (credenciais de banco, chaves de assinatura, credenciais de broker, tokens de integração) de variáveis de ambiente ou de um cofre de segredos, e MUST NOT conter segredos versionados no repositório.

#### Scenario: Banco de dados conforme ambiente
- **WHEN** a aplicação inicia em ambiente local
- **THEN** ela usa SQLite como banco de dados

#### Scenario: Banco de dados de produção
- **WHEN** a aplicação inicia em ambiente de deploy
- **THEN** ela usa PostgreSQL e ignora a configuração de SQLite

#### Scenario: Configuração obrigatória ausente
- **WHEN** a aplicação inicia sem uma variável de ambiente obrigatória em produção
- **THEN** a inicialização falha com mensagem explícita nomeando a variável ausente e não expõe valores de outras variáveis

#### Scenario: Segredo versionado
- **WHEN** um arquivo de configuração com credenciais reais é adicionado ao controle de versão
- **THEN** a verificação automatizada do repositório acusa a presença do segredo e falha

### Requirement: Shell responsivo com menus funcionais
O sistema SHALL apresentar um shell de navegação comum com menus funcionais para Inventário, Dashboards, Dados de Produção, Relatórios (Power BI) e Administração, adaptando-se a telas de desktop e de celular.

#### Scenario: Navegação por menu
- **WHEN** o usuário autenticado abre a aplicação
- **THEN** ele vê o menu com as seções permitidas ao seu perfil e navega entre elas sem recarregar a página inteira

#### Scenario: Menu restrito por perfil
- **WHEN** um usuário sem permissão administrativa abre a aplicação
- **THEN** a opção de Administração não aparece no menu

#### Scenario: Uso em tela pequena
- **WHEN** a aplicação é aberta em viewport de 375 px de largura
- **THEN** o menu pode ser recolhido, as tabelas não exigem rolagem horizontal da página inteira e os controles continuam acionáveis por toque

### Requirement: Indicação de disponibilidade do serviço
O sistema SHALL expor um endpoint público de verificação de saúde que informa se a API e a conexão com o banco estão operacionais.

#### Scenario: Serviço saudável
- **WHEN** o endpoint de saúde é consultado com a API e o banco operacionais
- **THEN** a resposta é 200 com indicação de banco disponível

#### Scenario: Banco indisponível
- **WHEN** o endpoint de saúde é consultado e a conexão com o banco falha
- **THEN** a resposta é 503 indicando qual dependência está indisponível, sem expor detalhes internos da conexão

### Requirement: Suítes de teste automatizadas
O sistema SHALL manter suítes de testes unitários no backend e no frontend, executáveis por um comando único por camada, cobrindo autenticação, permissões por perfil, inventário, ordens, filtros e ingestão de dados de produção.

#### Scenario: Execução da suíte do backend
- **WHEN** o comando de testes do backend é executado
- **THEN** os testes rodam contra um banco isolado e o resultado é sucesso ou falha com relatório legível

#### Scenario: Execução da suíte do frontend
- **WHEN** o comando de testes do frontend é executado
- **THEN** os testes de componentes e de estado rodam em ambiente isolado e reportam o resultado

#### Scenario: Falha de teste bloqueia a pipeline
- **WHEN** a pipeline de integração executa as duas suítes e qualquer teste falha
- **THEN** a pipeline é marcada como falha e o artefato não é publicado
